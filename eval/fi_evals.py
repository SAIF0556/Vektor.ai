"""Future AGI evals on SAVED replies: is each reply supported by the evidence the agent had?

    make fi-evals                                        (= the command below, in the separate Python 3.14 env)
    UV_PROJECT_ENVIRONMENT=.venv-fi-evals uv run --python 3.14 --group fi-evals \
        python eval/fi_evals.py [--run final] [--model turing_flash] [--evals a,b] [--trace] [--limit N]

Reads eval/results/<run>/full.json (written by eval/run_eval.py). It does not run the agent and makes no SIE call.
For every item with a reply it builds a context from what the agent saw: the SOP passages it cited (or, if it cited
none, the passages it retrieved), the error codes it recognised, the plate / ID match results, the Fleet Portal snapshot
and the sender's masked message. Then it scores the reply against that context with `fi.evals.evaluate`:

- default (no --model): the local `faithfulness` metric, in process, no keys, no credits. Without the `[nli]` extra it
  is a word-overlap heuristic: replies in Hinglish or Devanagari scored against English SOP text overlap little and
  score low for reasons that are not hallucination. Read it as a smoke signal, not a hallucination rate.
- --model turing_flash|turing_small|turing_large: Future AGI's hosted judges (`context_adherence`, `groundedness`,
  `detect_hallucination` by default). Needs FI_API_KEY and FI_SECRET_KEY; costs credits (about 3 calls per reply).
- --trace: also send each item's eval results to the Future AGI project as EVALUATOR spans (needs the keys).

Writes eval/results/<run>/fi_evals.json and fi_evals.md. An eval whose input was rejected comes back from the SDK as
score 0.0 with status "completed" and a reason "Input validation failed ..."; those are counted as errors, not fails.
Everything sent (reply and context) is masked first with the app's PII masker.

Default run is `final` (the 60-message development set). `--run holdout` scores the saved held-out replies for the
report only: held-out results must never be used to justify a code change (see docs/eval.md, the blind held-out rule).
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
import warnings
from collections import defaultdict
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.obs.fi_trace import scrub  # noqa: E402

LOCAL_EVALS = ["faithfulness"]
HOSTED_EVALS = ["context_adherence", "groundedness", "detect_hallucination"]
PORTAL_SKIP = {"available", "fetched_at"}
MAX_CONTEXT = 12000  # characters; SOP passages first, so facts are what gets cut on a very large snapshot


# ------------------------------------------------------------------ context
def _flatten(prefix: str, value: Any, out: list[str]) -> None:
    if value is None or value == [] or value == {}:
        return
    if isinstance(value, dict):
        for k, v in value.items():
            _flatten(f"{prefix}.{k}" if prefix else str(k), v, out)
    elif isinstance(value, list):
        for i, v in enumerate(value):
            _flatten(f"{prefix}[{i}]", v, out)
    else:
        out.append(f"{prefix}: {value}")


def build_context(item: dict) -> dict:
    """{context, input, sources}: the evidence a reply may rely on, masked. `sources` lists what went in."""
    evid = item.get("evidence") or {}
    ev = evid.get("ev") or {}
    plan = evid.get("plan") or {}
    sop = ev.get("sop") or {}
    hits = sop.get("hits") or []
    cited = list(dict.fromkeys((plan.get("sop_chunk_ids") or []) + (sop.get("cited_chunk_ids") or [])))
    chosen = [h for h in hits if h.get("chunk_id") in cited] or hits
    parts: list[str] = []
    sources: list[str] = []
    for h in chosen:
        parts.append(f"[{h.get('chunk_id')}] {h.get('title') or ''}\n{h.get('text') or ''}".strip())
        sources.append(f"sop:{h.get('chunk_id')}")
    facts: list[str] = []
    for e in ev.get("error_codes") or []:
        facts.append(f"Error code {e.get('code')}: {e.get('title')} (SOP {e.get('sop')}, module {e.get('module')})")
    for m in ev.get("matches") or []:
        best = m.get("best") or {}
        facts.append(f"Match for {m.get('query')}: {m.get('status')}"
                     + (f", best {best.get('id')} ({best.get('display')}) confidence {best.get('confidence')}" if best else ""))
    portal = {k: v for k, v in (ev.get("portal") or {}).items() if k not in PORTAL_SKIP}
    if (ev.get("portal") or {}).get("available") is False:
        facts.append("Fleet Portal: unavailable")
    _flatten("portal", portal, facts)
    for t in ev.get("open_tickets") or []:
        _flatten("open_ticket", t, facts)
    for kind, present in (("error_codes", ev.get("error_codes")), ("matches", ev.get("matches")), ("portal", portal),
                          ("open_tickets", ev.get("open_tickets"))):
        if present:
            sources.append(kind)
    if facts:
        parts.append("Facts the agent had:\n" + "\n".join(facts))
    message = ev.get("masked_text") or ""
    if message:
        parts.append(f"Sender's message (masked):\n{message}")
        sources.append("message")
    context = scrub("\n\n".join(parts))
    if len(context) > MAX_CONTEXT:
        context = context[:MAX_CONTEXT]
    return {"context": context, "input": scrub(message), "sources": sources}


# ------------------------------------------------------------------ scoring
def classify(r: Any) -> str:
    """pass | fail | error. Input errors come back as status=completed, score 0.0, reason 'Input validation failed'."""
    status = getattr(r, "status", None)
    reason = str(getattr(r, "reason", "") or "")
    score = getattr(r, "score", None)
    if status != "completed" or getattr(r, "error", None) or score is None or reason.startswith("Input validation failed"):
        return "error"
    passed = getattr(r, "passed", None)
    if passed is None:
        passed = score >= 0.5
    return "pass" if passed else "fail"


def run_one(evaluate: Callable, name: str, output: str, ctx: dict, model: str | None, keys: dict) -> dict:
    kwargs: dict[str, Any] = {"output": output, "context": ctx["context"]}
    if model:
        kwargs.update({"model": model, "input": ctx["input"] or output, **keys})
    t0 = time.perf_counter()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            r = evaluate(name, **kwargs)
        except Exception as exc:  # noqa: BLE001  one bad call must not stop the run
            return {"score": None, "passed": None, "result": "error", "reason": f"{type(exc).__name__}: {exc}"[:300],
                    "latency_ms": round((time.perf_counter() - t0) * 1000, 1), "heuristic": False}
    heuristic = any("word-overlap" in str(w.message) for w in caught)
    return {"score": getattr(r, "score", None), "passed": getattr(r, "passed", None), "result": classify(r),
            "reason": str(getattr(r, "reason", "") or getattr(r, "error", "") or "")[:300],
            "latency_ms": round(getattr(r, "latency_ms", None) or (time.perf_counter() - t0) * 1000, 1),
            "heuristic": heuristic}


def score_items(items: list[dict], evaluate: Callable, evals: list[str], model: str | None = None,
                keys: dict | None = None, on_item: Callable | None = None) -> list[dict]:
    out = []
    for it in items:
        got = it.get("got") or {}
        reply = got.get("reply")
        if not reply:
            continue
        ctx = build_context(it)
        output = scrub(reply)
        row = {"id": it.get("id"), "incident_id": it.get("incident_id"), "action": got.get("action"),
               "language": got.get("language"), "label_action": (it.get("label") or {}).get("action"),
               "sop_top": got.get("sop_top"), "reply": output, "context_sources": ctx["sources"],
               "context_chars": len(ctx["context"]), "evals": {}}
        if not it.get("evidence"):
            row["note"] = "no saved evidence: context is empty"
        for name in evals:
            row["evals"][name] = run_one(evaluate, name, output, ctx, model, keys or {})
        if on_item:
            on_item(row, ctx)
        out.append(row)
    return out


def _rate(rows: list[dict], name: str) -> dict:
    res = [r["evals"][name] for r in rows if name in r["evals"]]
    n_pass = sum(1 for x in res if x["result"] == "pass")
    n_fail = sum(1 for x in res if x["result"] == "fail")
    n_err = sum(1 for x in res if x["result"] == "error")
    scores = [x["score"] for x in res if x["result"] != "error" and x["score"] is not None]
    scored = n_pass + n_fail
    return {"n": len(res), "pass": n_pass, "fail": n_fail, "error": n_err,
            "pass_rate": round(n_pass / scored, 4) if scored else None,
            "mean_score": round(statistics.fmean(scores), 4) if scores else None}


def summarise(rows: list[dict], evals: list[str]) -> dict:
    by: dict[str, dict] = {}
    for name in evals:
        groups: dict[str, dict[str, list]] = {"language": defaultdict(list), "action": defaultdict(list)}
        for r in rows:
            groups["language"][r.get("language") or "?"].append(r)
            groups["action"][r.get("action") or "?"].append(r)
        by[name] = {"overall": _rate(rows, name),
                    "by_language": {k: _rate(v, name) for k, v in sorted(groups["language"].items())},
                    "by_action": {k: _rate(v, name) for k, v in sorted(groups["action"].items())}}
    return by


# ------------------------------------------------------------------ report
def _pct(rate: dict) -> str:
    scored = rate["pass"] + rate["fail"]
    return f"{rate['pass']}/{scored} ({rate['pass_rate'] * 100:.1f}%)" if scored else "n/a"


def render_md(result: dict) -> str:
    L = [f"# Future AGI evals: run `{result['run']}`", ""]
    L.append(f"Scored {result['n_scored']} saved replies from `{result['source']}` ({result['n_items']} items, "
             f"{result['n_items'] - result['n_scored']} without a reply). Engine: **{result['engine']}**. "
             f"Finished {result['finished_at']}. No agent run and no SIE call: this scores what the agent already sent.")
    L.append("")
    if result["run"] == "holdout":
        L += ["> Held-out set: report only. These results must never be used to justify a code change.", ""]
    if result["heuristic"]:
        L += ["> **Local word-overlap heuristic.** The `faithfulness` metric ran without its NLI model (the `[nli]` extra "
              "is not installed), so a claim counts as supported when its words overlap the context. Replies in Hinglish "
              "(hi-Latn) or Devanagari (hi-Deva) are scored against English SOP text and overlap little: they score low "
              "for reasons that are not hallucination. Ticket and hold replies also name IDs the agent created after the "
              "evidence was gathered (ticket ids, `act_...` hold refs), which are not in the context. Worse, the heuristic "
              "calls a claim a contradiction whenever more than half its words overlap the context and the context "
              "contains a negation word (not, no, never...) that the claim lacks; SOP text nearly always has one, so a "
              "sentence copied word for word from a cited SOP passage can score as unsupported (checked by hand on one "
              "item). Treat these numbers as a smoke signal, not a hallucination rate; the hosted judges "
              "(`--model turing_flash`) are the hallucination check.", ""]
    L += ["A result is **pass** or **fail** by the metric's own threshold, and **error** when the eval could not score "
          "(bad input, call failed). Pass rate = pass / (pass + fail); errors are listed, not counted as fails.", ""]
    for name, s in result["summary"].items():
        o = s["overall"]
        L += [f"## {name}", "", "| Slice | Pass rate | Fail | Error | Mean score |", "|---|---|---|---|---|",
              f"| **all** | {_pct(o)} | {o['fail']} | {o['error']} | {o['mean_score']} |"]
        for k, v in s["by_language"].items():
            L.append(f"| language `{k}` | {_pct(v)} | {v['fail']} | {v['error']} | {v['mean_score']} |")
        for k, v in s["by_action"].items():
            L.append(f"| action `{k}` | {_pct(v)} | {v['fail']} | {v['error']} | {v['mean_score']} |")
        L.append("")
    names = list(result["summary"])
    L += ["## Per item", "", "| Item | Action | Language | " + " | ".join(names) + " | Reason |",
          "|---|---|---|" + "---|" * len(names) + "---|"]
    for r in result["items"]:
        cells = []
        for n in names:
            e = r["evals"].get(n) or {}
            sc = "-" if e.get("score") is None else f"{e['score']:.2f}"
            cells.append(f"{sc} {e.get('result', '')}")
        reason = (r["evals"].get(names[0]) or {}).get("reason", "").replace("|", "/").replace("\n", " ")[:90] if names else ""
        L.append(f"| {r['id']} | {r['action']} | {r['language']} | " + " | ".join(cells) + f" | {reason} |")
    L.append("")
    return "\n".join(L)


# ------------------------------------------------------------------ tracing (--trace)
def make_trace_hook(exporter) -> Callable:
    """One EVALUATOR span per item (session.id = incident id) with a child span per eval result."""
    from fi_instrumentation.fi_types import FiSpanKindValues
    from opentelemetry.trace import set_span_in_context

    tracer = exporter.tracer

    def hook(row: dict, ctx: dict) -> None:
        try:
            attrs = {"session.id": row["incident_id"] or row["id"], "gaadidesk.eval_item": row["id"],
                     "gaadidesk.action": row["action"] or "", "gaadidesk.language": row["language"] or "",
                     "input.value": ctx["context"][:4000], "output.value": row["reply"]}
            root = tracer.start_span("reply_eval", fi_span_kind=FiSpanKindValues.EVALUATOR, attributes=attrs)
            c = set_span_in_context(root)
            for name, e in row["evals"].items():
                a = {"gen_ai.evaluation.name": name, "gen_ai.evaluation.score.label": e["result"],
                     "gen_ai.evaluation.explanation": scrub(e["reason"])}
                if e["score"] is not None:
                    a["gen_ai.evaluation.score.value"] = float(e["score"])
                tracer.start_span(f"eval.{name}", context=c, fi_span_kind=FiSpanKindValues.EVALUATOR, attributes=a).end()
            root.end()
        except Exception as exc:  # noqa: BLE001
            print(f"  trace export failed for {row['id']}: {exc}", file=sys.stderr)

    return hook


# ------------------------------------------------------------------ main
def run(run_name: str, model: str | None, evals: list[str], trace: bool, limit: int | None,
        evaluate: Callable | None = None, results_dir: Path | None = None) -> dict:
    base = (results_dir or ROOT / "eval" / "results") / run_name
    src = base / "full.json"
    data = json.loads(src.read_text())
    items = data["items"][:limit] if limit else data["items"]
    keys: dict = {}
    exporter = None
    if model or trace:
        from app.obs.fi_settings import FiSettings

        fs = FiSettings()
        if not fs.enabled:
            raise SystemExit("--model turing_* and --trace need FI_API_KEY and FI_SECRET_KEY (in .env or the environment)")
        keys = {"fi_api_key": fs.fi_api_key.strip(), "fi_secret_key": fs.fi_secret_key.strip()} if model else {}
        if trace:
            from app.obs.fi_trace import setup_fi_tracing

            exporter = setup_fi_tracing(fs)
            if exporter is None:
                raise SystemExit("--trace: Future AGI tracing setup failed (see the warning above)")
            try:  # we write our own EVALUATOR spans; stop fi.evals adding orphan ones through the global provider
                from fi.evals.otel.enrichment import disable_auto_enrichment
                disable_auto_enrichment()
            except Exception:  # noqa: BLE001
                pass
    if evaluate is None:
        from fi.evals import evaluate
    hook = make_trace_hook(exporter) if exporter else None
    rows = score_items(items, evaluate, evals, model, keys, on_item=hook)
    if exporter:
        exporter.shutdown()
    heuristic = any(e.get("heuristic") for r in rows for e in r["evals"].values())
    engine = (f"hosted Future AGI {model}" if model else
              "local fi.evals (word-overlap heuristic, no NLI model)" if heuristic else "local fi.evals")
    try:
        source = str(src.relative_to(ROOT))
    except ValueError:
        source = str(src)
    result = {"run": run_name, "source": source, "engine": engine, "model": model, "evals": evals, "heuristic": heuristic,
              "finished_at": datetime.now().isoformat(timespec="seconds"), "n_items": len(items), "n_scored": len(rows),
              "summary": summarise(rows, evals), "items": rows}
    (base / "fi_evals.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
    (base / "fi_evals.md").write_text(render_md(result))
    return result


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--run", default="final", help="eval/results/<run>/full.json (default: final, the development set)")
    ap.add_argument("--model", default=None, help="turing_flash | turing_small | turing_large (hosted; needs FI keys)")
    ap.add_argument("--evals", default=None, help="comma-separated eval names (default depends on --model)")
    ap.add_argument("--trace", action="store_true", help="also send results to the Future AGI project (needs FI keys)")
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    evals = [e.strip() for e in a.evals.split(",") if e.strip()] if a.evals else (HOSTED_EVALS if a.model else LOCAL_EVALS)
    res = run(a.run, a.model, evals, a.trace, a.limit or None)
    print(f"{res['engine']}: {res['n_scored']} replies scored -> eval/results/{a.run}/fi_evals.md")
    for name, s in res["summary"].items():
        o = s["overall"]
        print(f"  {name}: pass {_pct(o)}, fail {o['fail']}, error {o['error']}, mean {o['mean_score']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
