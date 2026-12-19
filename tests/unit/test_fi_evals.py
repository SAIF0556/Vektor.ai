"""eval/fi_evals.py with `evaluate` replaced by a fake: context building, error-vs-fail handling, masking, output files.

No network, no keys, and ai-evaluation does not need to be installed (the fake is passed in)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field

import pytest

from eval import fi_evals


@dataclass
class R:
    score: float | None
    passed: bool | None = None
    reason: str = ""
    status: str = "completed"
    error: str | None = None
    latency_ms: float = 1.0
    metadata: dict = field(default_factory=dict)


def _item(iid: str, reply: str | None, *, action="reply_sop", lang="en", cited=("SOP-A#2",), evidence=True) -> dict:
    hits = [{"chunk_id": "SOP-A#1", "sop_id": "SOP-A", "title": "Assign", "text": "Open Assign and pick the driver."},
            {"chunk_id": "SOP-A#2", "sop_id": "SOP-A", "title": "Unassign", "text": "Press End assignment first."}]
    ev = {"masked_text": "MH12RS4408 assign nahi ho rahi, call +91 98765 43210",
          "sop": {"hits": hits, "cited_chunk_ids": []},
          "error_codes": [{"code": "ASN-409", "title": "Vehicle already mapped", "sop": "SOP-A", "module": "assignment"}],
          "matches": [{"query": "MH12RS4408", "status": "matched",
                       "best": {"id": "MH12RS4408", "display": "MH 12 RS 4408", "confidence": 1.0}}],
          "portal": {"available": True, "fetched_at": "2026-12-08", "vehicle": {"reg_canonical": "MH12RS4408", "hub": "Pune"},
                     "active_assignment": {"dp_id": "DP22810", "driver_status": "inactive"}, "open_work_orders": []},
          "open_tickets": []}
    return {"id": iid, "incident_id": f"I-{iid}", "label": {"action": action},
            "got": {"action": action, "language": lang, "reply": reply, "sop_top": "SOP-A"},
            "evidence": {"ev": ev, "plan": {"sop_chunk_ids": list(cited)}} if evidence else None}


def test_context_uses_cited_sop_passages_and_facts():
    ctx = fi_evals.build_context(_item("e1", "x"))
    c = ctx["context"]
    assert "Press End assignment first." in c and "Open Assign" not in c  # only the cited chunk
    assert "Error code ASN-409: Vehicle already mapped" in c
    assert "Match for MH12RS4408: matched, best MH12RS4408" in c
    assert "portal.vehicle.hub: Pune" in c and "portal.active_assignment.dp_id: DP22810" in c
    assert "fetched_at" not in c and "open_work_orders" not in c
    assert "98765 43210" not in c and "MH12RS4408 assign nahi ho rahi" in c  # message masked, plate kept
    assert ctx["sources"][:1] == ["sop:SOP-A#2"] and {"error_codes", "matches", "portal", "message"} <= set(ctx["sources"])


def test_context_falls_back_to_retrieved_passages_when_nothing_cited():
    c = fi_evals.build_context(_item("e1", "x", cited=()))["context"]
    assert "Open Assign" in c and "Press End assignment first." in c


def test_context_without_evidence_is_empty():
    assert fi_evals.build_context(_item("e1", "x", evidence=False)) == {"context": "", "input": "", "sources": []}


@pytest.mark.parametrize("r,expected", [
    (R(1.0, True, "1/1 claims supported"), "pass"),
    (R(0.4, False, "0/1 claims supported"), "fail"),
    (R(0.7, None), "pass"),
    (R(0.0, False, "Input validation failed: query Field required"), "error"),
    (R(None, None, status="failed", error="Local metric 'x' not found in registry"), "error"),
    (R(0.9, True, status="failed"), "error")])
def test_classify_error_vs_fail(r, expected):
    assert fi_evals.classify(r) == expected


def test_run_writes_files_and_counts_errors_apart(tmp_path):
    run_dir = tmp_path / "final"
    run_dir.mkdir()
    items = [_item("e1", "Press End assignment first, call +91 98765 43210", lang="en"),
             _item("e2", "Kuch bhi", lang="hi-Latn", action="raise_ticket"),
             _item("e3", None, action="ignore"),
             _item("e4", "bad input", lang="hi-Latn", action="raise_ticket")]
    (run_dir / "full.json").write_text(json.dumps({"items": items}))
    calls = []

    def fake_evaluate(name, **kw):
        calls.append((name, kw))
        out = kw["output"]
        if out.startswith("Press"):
            return R(1.0, True, "1/1 claims supported")
        if out.startswith("bad"):
            return R(0.0, False, "Input validation failed: context Field required")
        return R(0.4, False, "0/1 claims supported")

    res = fi_evals.run("final", None, ["faithfulness"], False, None, evaluate=fake_evaluate, results_dir=tmp_path)
    assert len(calls) == 3  # no call for the item without a reply
    assert all(set(kw) == {"output", "context"} for _, kw in calls)  # local: no model, no keys
    assert all("98765 43210" not in kw["output"] and "98765 43210" not in kw["context"] for _, kw in calls)
    o = res["summary"]["faithfulness"]["overall"]
    assert o == {"n": 3, "pass": 1, "fail": 1, "error": 1, "pass_rate": 0.5, "mean_score": 0.7}
    by_lang = res["summary"]["faithfulness"]["by_language"]
    assert by_lang["en"]["pass"] == 1 and by_lang["hi-Latn"]["fail"] == 1 and by_lang["hi-Latn"]["error"] == 1
    assert res["summary"]["faithfulness"]["by_action"]["raise_ticket"]["n"] == 2
    saved = json.loads((run_dir / "fi_evals.json").read_text())
    assert saved["n_items"] == 4 and saved["n_scored"] == 3 and saved["run"] == "final"
    row = saved["items"][0]
    assert {"id", "incident_id", "action", "language", "reply", "context_sources", "evals"} <= set(row)
    assert set(row["evals"]["faithfulness"]) == {"score", "passed", "result", "reason", "latency_ms", "heuristic"}
    md = (run_dir / "fi_evals.md").read_text()
    assert "## faithfulness" in md and "| **all** | 1/2 (50.0%) | 1 | 1 |" in md and "| e4 |" in md


def test_hosted_mode_passes_model_keys_and_input(tmp_path, monkeypatch):
    run_dir = tmp_path / "final"
    run_dir.mkdir()
    (run_dir / "full.json").write_text(json.dumps({"items": [_item("e1", "Press End assignment first.")]}))
    monkeypatch.setenv("FI_API_KEY", "k")
    monkeypatch.setenv("FI_SECRET_KEY", "s")
    seen = []
    res = fi_evals.run("final", "turing_flash", ["context_adherence"], False, None,
                       evaluate=lambda name, **kw: seen.append(kw) or R(0.9, True, "ok"), results_dir=tmp_path)
    assert seen[0]["model"] == "turing_flash" and seen[0]["fi_api_key"] == "k" and seen[0]["fi_secret_key"] == "s"
    assert "input" in seen[0] and "98765 43210" not in seen[0]["input"]
    assert res["engine"] == "hosted Future AGI turing_flash" and not res["heuristic"]


def test_hosted_mode_needs_keys(tmp_path, monkeypatch):
    (tmp_path / "final").mkdir()
    (tmp_path / "final" / "full.json").write_text(json.dumps({"items": []}))
    monkeypatch.setenv("FI_API_KEY", "")
    monkeypatch.setenv("FI_SECRET_KEY", "")
    with pytest.raises(SystemExit):
        fi_evals.run("final", "turing_flash", ["context_adherence"], False, None, evaluate=lambda *a, **k: None,
                     results_dir=tmp_path)


def test_evaluate_exception_is_an_error_not_a_crash():
    row = fi_evals.run_one(lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")), "faithfulness", "x",
                           {"context": "c", "input": ""}, None, {})
    assert row["result"] == "error" and "boom" in row["reason"]


def test_holdout_report_carries_the_report_only_note(tmp_path):
    (tmp_path / "holdout").mkdir()
    (tmp_path / "holdout" / "full.json").write_text(json.dumps({"items": [_item("h1", "Press End assignment first.")]}))
    fi_evals.run("holdout", None, ["faithfulness"], False, None, evaluate=lambda n, **k: R(1.0, True), results_dir=tmp_path)
    assert "must never be used to justify a code change" in (tmp_path / "holdout" / "fi_evals.md").read_text()
