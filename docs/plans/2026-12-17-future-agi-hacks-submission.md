# Adapt GaadiDesk for the Future AGI Hacks submission (Track 04, with the tracing/evals bonus)

_2026-12-17 · branch `main` · owner: project owner. Status lines are updated as work lands._

## Goal
GaadiDesk (a WhatsApp support-triage agent for a fleet company's "Fleet Portal") was built for another hackathon and never submitted. Submit it to Future AGI Hacks under **Track 04, Customer support and experience**. The submission is due **7 Jan 2027, 11:59 PM** (registration closes 31 Dec 11:59 PM IST; tracks go live 20 Dec). Judging: real problem 25%, works live 25%, doesn't hallucinate 25%, agent design 25%, bonus +10 for Future AGI tracing and evals shown in the demo.

The repo already covers most of the checklist. The gaps are: Future AGI tracing and evals (the bonus), a hackathon-specific README and submission text, removal of the old hackathon's framing, a public repo, and a re-cut demo that shows the traces and evals.

## Brief for the implementer
- Scope: W-1 to W-8 in order. Leave the decision logic, rules, thresholds and the held-out set untouched.
- Hard constraints (from `AGENTS.md`):
  - Never write, guess or search for the real company name. Use "the fleet company" and "Fleet Portal" only.
  - Every SIE call goes through `TracedSIE`/`FakeSIE`. Tracing is added by consuming the existing `sink` callback, not by calling `SIEClient` directly.
  - Files `app/contracts/`, `config/`, `docs/interfaces.md`, `app/sie/client.py`, `app/db.py`, `app/settings.py` are owner-controlled. Plan avoids editing them; if a change there turns out to be needed, stop and ask. New settings go in a new module (`app/obs/settings.py`), not `app/settings.py`.
  - Mask PII before anything is sent to Future AGI. Spans must carry masked text only (Aadhaar, PAN, DL, phone, bank). Plates and DP ids are fine.
  - Keys live in `.env` only. `.env` is already in `.gitignore`; add new keys to `.env.example`.
  - Tracing must be optional and fail open: with no `FI_API_KEY`, or on any exporter error, the pipeline behaves exactly as today. (This is observability, not a safety control; the guard and rules still fail closed.)
- The 40-message held-out set (`samples/eval_holdout.json`, hash in `samples/eval_holdout.sha256`) was run once, blind. Do not tune against it. Use the 60-message development set for any fix that an eval motivates, and report held-out numbers unchanged.
- Do not run git commands and do not commit; the owner commits and pushes.

## Baseline
| Project | Lint | Typecheck | Tests | Notes |
|---|---|---|---|---|
| repo root | `make lint` clean (part of `make check`) | none configured | `make check`: 2141 passed, 10 deselected (172 s, 17 Dec 2026) | No known failures. Live and ui tests are deselected by default. |

Untracked files at the start: `doomsday-pass-future-agi-hacks.png`, `index3.html`, `participant-guide.pdf`. Do not commit the pass image or the guide PDF (a participant pass with a name and number); check what `index3.html` is before deciding.

## How to verify
From the repo root:
- `make check`: green means ruff clean and the pytest count is at least 2141 passed.
- With no Future AGI keys set, `SIE_FAKE=1 uv run pytest -q tests/unit` passes (tracing is a no-op).
- Live (needs `SIE_API_KEY`, `FI_API_KEY`, `FI_SECRET_KEY` in `.env`; spends SIE credits): `make dev`, then `make replay`; the Future AGI project shows one trace per incident.

## Work items

### W-1 · high · bonus — Future AGI tracing via the existing SIE sink
- **Status:** Done 2026-12-19 offline (`app/obs/fi_trace.py`, wiring in `app/main.py` and `eval/run_eval.py`, 23 tests). Deviation: no auto-instrumentor; spans are built from the masked local `TraceEvent`s. Verified API notes: `docs/plans/2026-12-19-future-agi-api-notes.md`. Live check with real keys still to do.
- **Where:** `app/sie/client.py:40-57` (`SIECall`), `:101-111` (`sink` parameter), `:154` (`self.sink(rec)` in `finally`); sink is wired at `app/main.py:127` and `eval/run_eval.py:111` as `tracer.sie_sink` (`app/agent/trace.py`).
- **Problem:** No Future AGI instrumentation exists (verified: no `traceai`/`fi_instrumentation` reference in the repo). SIE calls are logged to the local trace only.
- **Impact:** No bonus. The guide requires "a trace of one full run of your agent, step by step".
- **Fix:**
  1. Add dependencies `fi-instrumentation-otel` and `ai-evaluation` (and `traceai-anthropic` only if the repo calls Anthropic directly; check `grep -rn "anthropic" app` first, it is in `pyproject.toml` but SIE is the provider on the main path). Install with `uv add`.
  2. New package `app/obs/` (new directory, not lead-owned): `settings.py` (reads `FI_API_KEY`, `FI_SECRET_KEY`, `FI_PROJECT_NAME`, default `gaadidesk`) and `fi_trace.py`.
  3. `fi_trace.py`: `register(project_name=..., project_type=ProjectType.OBSERVE)` once at start-up, only when both keys are set. Expose `incident_span(incident_id)` (root span per incident, attributes: language, action, rule id, matched entity status) and `sie_span_sink(next_sink)`, which wraps the existing sink: it calls `next_sink(rec)` first, then emits a child span per `SIECall` (name `sie.<step>`, attributes model, primitive, latency_ms, credits, status, n_items, input/output summary from `rec.summary`). Span start time is `rec.started_at`.
  4. Open the root span in `Pipeline.process` (`app/agent/pipeline.py:134`) via a small wrapper in `app/main.py` and `eval/run_eval.py` so no pipeline logic changes. Add child spans for non-SIE steps that decide things (match, rule engine, guard, send) by wrapping calls at their call sites in `app/main.py` only if wrapping is not possible from outside; otherwise use the `DecisionRecord` fields to attach them as span events after `process` returns.
  5. Shut down the provider on exit (`provider.shutdown()`), including in `eval/run_eval.py`.
  6. Redaction: span inputs/outputs come from already-masked text (`Pipeline._redact`, `app/agent/pipeline.py:580`). Add a unit test that feeds a message with an Aadhaar number, a phone and a PAN and asserts none appears in any exported span attribute (use an in-memory span exporter).
- **Test:** `tests/unit/test_fi_trace.py`: (a) no keys, so no provider is registered and the sink output is unchanged; (b) with an in-memory exporter, one `SIECall` gives one child span with the expected attributes; (c) the PII test above; (d) exporter exception does not propagate.
- **Files:** `pyproject.toml`, `uv.lock`, `app/obs/__init__.py`, `app/obs/settings.py`, `app/obs/fi_trace.py`, `app/main.py`, `eval/run_eval.py`, `.env.example`, `tests/unit/test_fi_trace.py`.
- **Effort:** medium

### W-2 · high · bonus — Future AGI evals on a small test set
- **Status:** Done 2026-12-19 offline (`eval/fi_evals.py`, `make fi-evals`). Deviation: `ai-evaluation` cannot install on Python 3.15 (fastuuid has no wheel), so it is an opt-in `fi-evals` group run in a separate Python 3.14 env `.venv-fi-evals`. Local word-overlap faithfulness on the dev set: 8/55, which is not a hallucination rate (see `eval/results/final/fi_evals.md`). Hosted run (`--model turing_flash`) needs keys.
- **Where:** `eval/run_eval.py`, `eval/metrics.py`, `eval/report.py`; reply and SOP answer text is in each result's `DecisionRecord` JSON under `eval/results/final/full.json` (development set) and `eval/results/holdout/full.json`.
- **Problem:** Evals so far measure action correctness only (`eval/metrics.py`). Nothing scores whether a reply is faithful to its evidence.
- **Impact:** The "doesn't hallucinate" criterion (25%) and the bonus ask for scored evidence.
- **Fix:** New `eval/fi_evals.py`: for each decision record that sent an SOP answer, call `fi.evals.evaluate("faithfulness", output=<reply>, context=<retrieved SOP passages>)`; for ticket and clarification replies score `faithfulness` against the evidence block (IDs, portal state). Also run one hallucination-type check if the library exposes it (confirm the template names in the `ai-evaluation` docs; the guide shows only `faithfulness`). Write `eval/results/<run>/fi_evals.json` and `.md` with per-item scores and a pass rate, and print a summary. Run on the 60-message development set first, then once on the held-out set for reporting only. Log the evaluation results to the Future AGI project so they show in the dashboard.
- **Test:** `tests/unit/test_fi_evals.py` with `evaluate` mocked: checks the context is built from SOP passages, that PII-masked text is what is sent, and the output file shape. A live run is a manual verification step.
- **Files:** `eval/fi_evals.py`, `Makefile` (target `fi-evals`), `docs/eval.md` (new section), `tests/unit/test_fi_evals.py`.
- **Effort:** medium

### W-3 · high · bonus — Find and fix one real defect using a trace or eval
- **Status:** Planned. Candidates seen so far (confirm in a real Future AGI trace or hosted eval first): planner time counted twice in `timings_ms` (`llm.plan` larger than `total`, `app/agent/trace.py:61`); `mask()` misses a spaced mobile (`+91 98765 43210`) and a keyword-less 12-digit Aadhaar with a failing checksum (`app/ingest/redact.py`). Rejected: 'ho jayegi' in demo record I-20261209-0004 repeats the SOP's own sentence, not a promise.
- **Where:** to be determined by the eval output.
- **Problem:** The guide's bonus needs "one thing you fixed because a trace or eval showed it was wrong". Candidate sources: a low faithfulness score on an SOP answer; a slow step visible in a trace (the repo notes a cold first call can take over 60 s); the eight held-out misses listed in `eval/results/holdout/report.md`.
- **Fix:** Pick the lowest-scoring or slowest case from the development-set run, change code or prompt, re-run the same items, and record before and after scores in `docs/eval.md`. Keep a screenshot of the failing trace and of the passing one.
- **Test:** A regression test for the fixed case in `tests/golden` or `tests/unit`.
- **Files:** depends on the finding. Respect the owner-controlled files list; ask before touching them.
- **Effort:** medium; this is the only item with real uncertainty.

### W-4 · high · submission — README for Future AGI Hacks
- **Status:** Draft done 2026-12-19; `[[FI: ...]]` and `[[LINK: ...]]` slots left for the owner.
- **Where:** `README.md:1-8` (summary and "Superlinked has permission to republish..." at line 8), `:10-20` (demo placeholder `[[LINK: demo video]]`), the SIE models table (line 50 onward).
- **Problem:** README is written for the old hackathon and has unfilled placeholders. The guide requires: public GitHub repo with a clear README, setup steps another team can follow, track/stack/problem, trace and eval screenshots, and one paragraph on how the agent avoids hallucinating.
- **Fix:** Rewrite the top of the README to carry, in this order: problem and user (who the business is and what slow replies cost, "fleet company" only), track (Track 04), what the agent does alone vs. what needs a human, stack, a section **How GaadiDesk avoids hallucinating** (one paragraph; source it from the existing mechanisms: threshold-gated matching returning `no_match`/`ambiguous`, declarative rules in `config/rules.yaml`, cited SOP answers, the guard with fixed-template fallback, held approvals; plus the new faithfulness eval numbers), Future AGI section with the trace and eval screenshots, setup steps. Remove the "Superlinked has permission to republish" line (that permission applied to the other event; ask the owner if it should stay as general permission, see D-3). Keep the SIE model table as the stack description.
- **Test:** Follow the README setup steps in a fresh clone in a temp directory with `SIE_FAKE=1`: `uv sync`, `make seed`, `make check` all succeed. `grep -n "\[\[" README.md` returns nothing.
- **Files:** `README.md`, `docs/media/` (new screenshots).
- **Effort:** small

### W-5 · medium · submission — Replace the old submission kit
- **Status:** Done 2026-12-19 (old kit at `docs/archive/SUBMISSION-infer-a-thon.md`, new `SUBMISSION.md`, deck outline updated). `AGENTS.md:4` updated at the owner's request (D-4).
- **Where:** `SUBMISSION.md:1-30` (Infer-a-thon fields), `:57`, `:108-121` ("How does your project use Superlinked SIE?"), `:217`, `:230`, `:304`; `AGENTS.md:4` ("Hackathon: Infer-a-thon Track 1, due 7 Dec 2026"); `docs/deck/outline.md:6`; `docs/media/demo-script.md:24,42`.
- **Problem:** These name the previous event, its track and its deadline. `SUBMISSION.md` is a form-answer kit for that event.
- **Impact:** Stale or wrong claims in the repo that judges will read.
- **Fix:** Move the old file to `docs/archive/SUBMISSION-infer-a-thon.md` (or delete, see D-3). Write a new `SUBMISSION.md` mapping the guide's checklist items to files and links: repo URL, setup steps, demo video link, track/stack/problem, trace and eval screenshots, the hallucination paragraph. Update `AGENTS.md:4` to the new event and date (this is a project instruction file, so the owner should confirm the edit). Keep SIE mentions where they describe the stack; remove only event framing.
- **Test:** `grep -rIn -i "infer-a-thon" --exclude-dir=.venv --exclude-dir=.git .` returns only the archived file, if kept.
- **Files:** `SUBMISSION.md`, `docs/archive/...`, `AGENTS.md`, `docs/deck/outline.md`, `docs/media/demo-script.md`.
- **Effort:** small

### W-6 · medium · submission — Re-cut the 2-3 minute demo video
- **Status:** Script done 2026-12-19 (`docs/media/demo-script-future-agi.md`); owner records after the live Future AGI run.
- **Where:** existing video `docs/media/gaadidesk-demo.mp4` (about 3 minutes, narration says "Every model call here is a live call to Superlinked's SIE", `docs/media/gaadidesk-demo.srt`); script `docs/media/demo-script.md`; recorder state under `docs/media/state/` (git-ignored).
- **Problem:** The existing cut targets the other judges. The guide wants 2-3 minutes showing the agent live, plus the Future AGI trace of one full run, the evals with scores, and the fix.
- **Fix:** Update the script: problem (20 s), live run of 3 demo cases (D-cases in `samples/demo.json`: a how-to, a bug ticket, a held invoice) (70 s), the Future AGI trace of one run step by step (25 s), eval scores (20 s), the defect found and fixed (25 s), the hallucination story (10 s). Record from a real `make dev` run with live SIE. Keep PII masked in anything on screen. This step needs the owner's machine and keys.
- **Test:** Final video is under 3:00 and every number spoken matches `docs/eval.md`.
- **Files:** `docs/media/demo-script.md`, new video file, `docs/media/demo_timeline.json` if the recorder is reused.
- **Effort:** medium (human-in-the-loop)

### W-7 · medium · hygiene — Repo ready to be public
- **Status:** Done 2026-12-19: `.gitignore` covers the pass image, guide PDF and `.venv-fi-evals/`; secrets scan found only placeholders; fresh-copy install and `make check` run by the orchestrator.
- **Where:** repo root; `.gitignore`; `git remote` is `https://github.com/SAIF0556/GaadiDesk.git`.
- **Problem:** The guide requires a public repo with keys kept out. Untracked files include the participant pass and guide. `gaadidesk.db*` and `logs/`/`traces/` exist locally.
- **Fix:** Add `doomsday-pass-*.png` and `participant-guide.pdf` to `.gitignore` (or move them out of the repo). Scan the tracked tree and history for secrets (`git ls-files | xargs grep -n -i "api[_-]key\|secret"`, and check no `.env` was ever committed with `git log --all --full-history -- .env`; read-only git commands are fine, but the owner should run them if the no-git rule is to be kept strictly). Grep for the real company name is **not** to be done by the assistant (project rule); the owner should confirm by eye that the demo media and sample data do not show it. Confirm `LICENSE` (Apache-2.0) is acceptable for this event.
- **Test:** Fresh clone in a temp directory: `uv sync && make seed && make check` passes with no `.env`.
- **Files:** `.gitignore`, possibly `.env.example`.
- **Effort:** small

### W-8 · low · submission — Submission-day checklist
- **Status:** Planned (owner actions listed in `SUBMISSION.md`).
- **Where:** `SUBMISSION.md` (new).
- **Fix:** Owner actions, in order: register at `spaces.geekroom.co.in/hackathons/future-agi-hacks` by 31 Dec 11:59 PM IST; create a Future AGI account and project and set the three keys in `.env`; run W-1 to W-3 live and take screenshots; make the repo public; upload the demo video; submit by 7 Jan 11:59 PM, ideally a few days early.
- **Effort:** small

## Open decisions
| ID | Question | Options | Recommended |
|---|---|---|---|
| D-1 | Does the event's rules allow a project started before the build window (starts 20 Dec)? The guide says "Build any agent" but also "during the build" for tracing. | Ask organisers on the hackathon channel; or disclose in the README that the base system pre-dates the event and the Future AGI layer, evals and fixes were built during it | Do both: ask, and disclose. Do not hide the history; the git log shows it. |
| D-2 | Use the held-out set in the Future AGI eval run? | Report-only run; or development set only | Dev set for fixes, held-out for report-only (see Brief). |
| D-3 | Keep or drop the old-event files and the "Superlinked has permission to republish" line? | Archive; delete; keep line | Archive the kit, drop the line unless the owner wants the permission to stay. |
| D-4 | `AGENTS.md` is a project instruction file; update its hackathon line? | Yes; leave | Done 2026-12-19 at the owner's request. |
| D-5 | Is a live SIE key available through 7 Jan for the demo and eval runs? Cold models can take 60-140 s. | Yes; no (use fake mode, weaker for "works live") | Needs yes; the "works live" criterion is 25%. |
| D-6 | What is `index3.html`? Untracked, unexplained. | Delete; ignore; include | Owner to say. |

## Out of scope / rejected
- Rewriting the agent on Omega, LangGraph or another framework: the guide allows any framework, and a rewrite adds risk for no scoring gain.
- Changing decision thresholds or rules to improve the held-out score: it would break the blind-evaluation claim.
- Deploying a hosted live demo: the guide asks for a demo video and a working setup; local run against the simulator and mock portal is sufficient.
- Connecting real WhatsApp or a real portal: not needed and carries privacy risk.
