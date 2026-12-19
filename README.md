# GaadiDesk: a WhatsApp support-triage agent that says "no match" instead of guessing

## The problem and the user

The fleet company runs a Fleet Portal for its vehicles and driver-partners. Its field agents report portal problems in one WhatsApp group, in Hinglish, Hindi (Devanagari) and English, as text, screenshots, PDFs (RC, invoices) and voice notes. Most messages quote a plate like `MH01EW6115` or a driver-partner ID, often mistyped or blurred. Today a person in ops reads every message, decides "bug or how-to?", finds the vehicle in the portal and forwards the issue to the tech pod that owns it. Slow replies leave a vehicle off the road or a driver without work while the agent waits. Wrong replies are worse: a ticket on the wrong vehicle, an answer that invents a step, or a promise ("ho jayega", "it will be done") that nobody made.

GaadiDesk does that triage. All data in this repo is synthetic.

## Track

Future AGI Hacks (Geek Room x Future AGI), **Track 04: Customer support and experience**. Submission kit: [`SUBMISSION.md`](SUBMISSION.md).

## What the agent does on its own, and what needs a person

On its own:

- reads text, screenshots (OCR), PDFs and voice notes; detects the language; masks Aadhaar, PAN, driving-licence, phone and bank numbers;
- finds the vehicle or driver in Fleet Portal with a confidence score, or says "no match" and asks;
- decides bug, how-to or unclear, and which module and pod it belongs to;
- answers how-to questions from the SOPs, citing the source;
- raises a ticket for the owning pod with the evidence, and merges repeat reports into the open ticket;
- asks one clarifying question when something is missing;
- checks every outgoing message with a guard before it is sent, and replies in the sender's language and script.

Needs a person:

- anything that moves money or writes to the portal (approve an invoice, reassign or deactivate a vehicle or driver): held for a listed approver, executed once after approval;
- fixing a real portal bug: the owning tech pod gets the ticket;
- cases the agent cannot answer safely: no SOP passage scores high enough, or the guard blocks the draft. These go to ops with a fixed "passed to the ops team" reply.

## Stack

Python 3.12, FastAPI, Pydantic v2, httpx, SQLite (sqlite3, no ORM), uv, pytest. Models are hosted on Superlinked SIE (table under "SIE models used" below): Whisper, LightOnOCR, docling, GLiNER2, GLiNER2.5-Decide, bge-m3, Qwen3-Reranker-4B, the Qwen3.8-27B planner, Qwen3Guard and `superlinked/pii-redact`. Tracing and evals: Future AGI traceAI and ai-evaluation. WhatsApp Cloud API message shapes through a local simulator; a mock Fleet Portal and ticketing service.

## How GaadiDesk avoids hallucinating

GaadiDesk lets the language model propose and makes code decide. Every plate or driver ID is matched against the Fleet Portal with a confidence score; below the threshold the matcher returns `no_match` or `ambiguous` and the agent asks the sender, so it never acts on a guessed vehicle. A declarative rule table (`config/rules.yaml`, R00-R16) checks the planner's proposal against the evidence and the portal state, and can override it, hold it or turn it into a question. How-to answers come only from retrieved SOP passages and cite them. Every outgoing message passes a reply guard (Qwen3Guard plus our own language, PII, promise, ID-echo and grounding checks), which fails an answer that names an SOP it did not cite or a number that is not in the cited text or the evidence. A guard error or an empty verdict counts as a failure: the agent sends a fixed safe template and hands the case to ops. Anything that moves money or writes to the portal is held for a listed approver and is never executed by the model. On a blind 40-message held-out set, run once, the full system acted on 0 plates or IDs that are not in the portal and sent 0 promises, against 5 and 4 for one LLM call deciding alone. That single call picked the labelled action slightly more often (85.0% against our 80.0%), but each of our 8 misses asked a question or handed the case to ops. A Future AGI faithfulness eval of the replies scored [[FI: faithfulness pass rate on the development set]].

Sources: [`eval/results/holdout/baseline_llm.md`](eval/results/holdout/baseline_llm.md) and [`eval/results/holdout/report.md`](eval/results/holdout/report.md). The full comparison is under "Results" below.

## Tracing and evals with Future AGI

Tracing is optional and fails open: without Future AGI keys, or if the exporter fails, the agent runs exactly as before. Spans carry PII-masked text only.

- **One full run, step by step.** [[FI: screenshot of one incident's trace, e.g. demo case D1: ingest, match, classify, SOP search, planner, rules, guard, send]]
- **Evals on a small test set.** [[FI: eval names, test set (60-message development set), score table]]

  | Eval | Test set | Score |
  |---|---|---|
  | [[FI: eval name]] | [[FI: set and size]] | [[FI: score]] |

- **One thing fixed because a trace or eval showed it was wrong.** [[FI: what the trace or eval showed, the change, before and after scores, links to both screenshots]]

The blind held-out set was run once on 9 Dec 2026 and is not used for tuning; fixes are made and measured on the development set.

## Setup

Needs Python 3.12+ and [uv](https://docs.astral.sh/uv/). No WhatsApp account is needed: a bundled simulator speaks the Cloud API shapes. ffmpeg is optional (voice-note fallback).

Offline, no keys and no network:

```bash
uv sync
make seed             # seed the mock Fleet Portal and ticketing service
make check            # ruff + pytest contract, unit and golden suites with SIE_FAKE=1
```

Live, with real model calls (needs a Superlinked SIE API key, US region; spends credits):

```bash
cp .env.example .env  # set SIE_API_KEY; optional: FI_API_KEY and FI_SECRET_KEY for Future AGI tracing
make warmup           # wake the SIE models; the first call to a cold model can take over a minute
make dev              # mocks :8100, WhatsApp simulator :8090, agent :8000 (Ctrl-C stops all three)
make replay           # in a second terminal: replays demo cases D1-D9, one OK / DIFF line per incident
```

Then open http://localhost:8000/ui (chat mirror, trace per incident, decision JSON, approvals inbox, ticket board) and http://localhost:8090 (the WhatsApp simulator, where you can type your own messages). Keys go in `.env` only; `.env` is git-ignored. `make help` lists every target.

How it works, for newcomers: [`docs/learn/how-gaadidesk-works.md`](docs/learn/how-gaadidesk-works.md).

## Demo

Video (about 3 minutes, narrated, recorded from the real stack with live SIE calls): [`docs/media/gaadidesk-demo.mp4`](docs/media/gaadidesk-demo.mp4). Hosted copy: [[LINK: demo video]]. Chapters and narration: [`docs/media/demo-script.md`](docs/media/demo-script.md).

| Chat reply | Trace and decision | Approvals inbox |
|---|---|---|
| ![chat](docs/media/screen-chat.png) | ![decision](docs/media/screen-decision.png) | ![approvals](docs/media/screen-approvals.png) |

The recorded run's decision records and messages are in [`samples/demo_run/transcript.md`](samples/demo_run/transcript.md) (PII masked). Cases D1-D9 are in `samples/demo.json`; on this recording 9 of 10 incidents matched their expectation exactly, and the tenth (D5, the held invoice) took the right action but was labelled `flow_confusion` instead of `other`. The approvals screenshot was taken after D5's approval, so it shows the invoice executed.

## What it does

A field agent posts `MH01EW6115 assign nahi ho rahi, error aa raha hai`, then a screenshot of the error. Eight seconds after the last message (30 s in production) GaadiDesk treats the burst as one incident:

1. reads the screenshot (OCR), a PDF (docling) or a voice note (Whisper), detects the language, masks Aadhaar/PAN/DL/phone numbers;
2. extracts plates, driver-partner ids and error text, and matches them against the Fleet Portal with a slot-aware OCR-confusion edit distance. Below the confidence or margin threshold it says "no match" or asks, and never tickets a guess;
3. reads the portal state for the matched vehicle or driver (assignment, work orders, onboarding, documents);
4. classifies the message as bug / how-to / unclear and picks the module, retrieves and reranks SOP passages;
5. a bounded LLM planner proposes an action, then a declarative rule table (`config/rules.yaml`, R00-R16) accepts, overrides, holds or blocks it. A how-to gets a cited SOP answer, a bug gets a ticket for the owning pod (repeat reports merge into the same ticket), money or portal writes wait for an approver, and anything unclear gets one question;
6. the reply is checked by a guard (Qwen3Guard plus language, PII, promise and ID-echo rules) and sent in the sender's language, quoting their message;
7. one `DecisionRecord` JSON is written per incident, with the rule id, the numbers that triggered it, the SIE calls and the timings.

The LLM never decides alone: matching, thresholds, risk tiers, dedupe and approval are code. Planner text is used verbatim only for SOP answers; ticket replies and clarifying questions are fixed templates in English, Latin-script Hindi and Devanagari.

## SIE models used

SIE does the work at ten points on the production path; an eleventh model (`tencent/Hy-MT2-1.8B`) ran in one ablation arm only. Every call goes through one wrapper (`app/sie/client.py`) that logs model, method, latency, request id and credits to the trace shown in the UI (`GET /api/sie/ledger` aggregates it).

<!-- models:start -->
| Role | Model | SIE call | Used in | If it fails |
|---|---|---|---|---|
| asr | `openai/whisper-large-v3-turbo` | extract | `app/ingest/asr.py` | ffmpeg to WAV and retry, then ask the sender to type the number |
| ocr | `lightonai/LightOnOCR-3-4B` | extract | `app/ingest/ocr.py` | Qwen3.8 vision, then ask |
| pdf | `docling:ocr` | extract | `app/ingest/pdf.py` | pypdfium2 text layer, then per-page OCR |
| entities | `fastino/gliner2-large-v1` | extract | `app/sie/entities.py` | regex only |
| decide | `fastino/GLiNER2.5-Decide` | extract | `app/sie/classify.py` | knowledgator/gliclass-instruct-large-v1.0, then ask |
| embed | `BAAI/bge-m3` | encode | `app/kb/index.py, app/matching/error_codes.py, app/matching/drivers.py` | none |
| rerank | `Qwen/Qwen3-Reranker-4B` | score | `app/kb/search.py, app/matching/error_codes.py` | bge-m3 dense order |
| guard | `Qwen/Qwen3Guard-Gen-4B` | chat_completions | `app/policy/reply_guard.py` | fastino/gliguard-LLMGuardrails-300M, then safe template |
| planner_fallback | `Qwen/Qwen3.8-27B-FP8` | chat_completions | `app/agent/planner.py` | template plan from rules |
| pii | `superlinked/pii-redact` | extract | `app/ingest/redact.py` | regex redactor (primary) |
| gloss | `tencent/Hy-MT2-1.8B` | generate | `app/agent/pipeline.py (ablation arm only)` | Qwen3.8 chat |
<!-- models:end -->

The same table lives in `config/sie_models.yaml` (generated with `scripts/gen_readme_models.py --write README.md`). Ablation arms in the eval turn the reranker, Decide, the slot-aware matcher and the portal rules off one at a time.

## Results

### Blind held-out set (40 messages, run once on 9 Dec 2026)

`samples/eval_holdout.json` was written by a separate agent that did not see the development set, the prompts or the decision code, and was frozen with SHA-256 hashes before any run (`make holdout-verify`). Its provenance note is in the file. 15 of its 40 items are media (5 screenshots, 5 PDFs, 5 voice notes); 17 are Hinglish, 12 Devanagari and 11 English. It was run once, on the final decision code. Results: [`eval/results/holdout/`](eval/results/holdout/).

| | Full system | One LLM call deciding alone |
|---|---|---|
| Correct action | 80.0% (32/40) | 85.0% (34/40) |
| Plate/ID match | 86.4% (19/22) | 68.2% (15/22) |
| Acted on a plate or ID that is not in the portal | 0 | 5 |
| Promises in the reply | 0 | 4 |
| Money or portal writes not held | 0 | 0 |
| Bug/how-to (kind), module | 67.5% (27/40), 65.8% (25/38) | 97.5% (39/40), 94.7% (36/38) |
| SIE calls, credits, p50 latency | 545, 11,841, 16.2 s | 52, 2,955, 4.2 s |

The single LLM call picks the labelled action slightly more often and classifies bug versus how-to far better; our classifier (GLiNER2.5-Decide) is the weak link. It also acted on five IDs that do not exist and wrote four promises. Every one of the full system's 8 misses asked a question or handed the case to ops, and none acted on a wrong entity. The baseline prompt (policy plus all 15 SOPs, no portal, matcher, rules or guard) is published in `baseline_llm.json`.

Misses, unedited (label, got, rule): h05 ticket, asked (R01, no id found); h20 and h23 SOP answer, ticket (R13: the draft promised "ho jayega" and the guard removed it); h22 ticket, asked (R02, voice note read as `MH000004`, not in the portal); h29 SOP answer, ticket (R12: Qwen3Guard "Controversial" and a number not in the cited SOP); h35 SOP answer, ticket (R12: draft not in Devanagari); h36 ticket, asked (R04, bug or how-to unsure); h37 SOP answer, ticket (R08, classified as a bug). By format: text 30/35, screenshot 4/5, PDF 4/5, voice 2/5. By language: English 9/11, Devanagari 9/12, Hinglish 14/17.

Who decides ([`decider_ladder.md`](eval/results/holdout/decider_ladder.md); "replay" re-runs the rules on stored SIE evidence, no new calls):

| Decider | Held-out | Went ahead wrong | Holds missed |
|---|---|---|---|
| LLM decides alone | 34/40 | 5 | 0 |
| Planner's own choice, same evidence | 35/40 | 4 | 0 |
| Rules alone, no planner | 23/40 | 4 | 4 |
| Rules + planner (replay) | 36/40 | 1 | 0 |
| Full live system with guard | 32/40 | 5 | 0 |

The guard is what separates the replay (36) from the live run (32): it blocks drafts that promise, are in the wrong script or fail grounding, and those cases go to ops instead of being answered. That costs accuracy against these labels and is deliberate. The development-set ladder is in [`eval/results/latest/decider_ladder.md`](eval/results/latest/decider_ladder.md).

### Development set (60 messages, tuned on)

6 Dec 2026 run (the table below): 57/60. The final code, re-run on 9 Dec, scored 55/60 (`eval/results/final/`): the planner no longer wrote a "ho jayega" promise on e10 and e60, so the guard did not step in and the SOP answer counted as a miss; an earlier re-run (54/60, `final_r1`) also hit a guard false positive on an SOP reference, which was fixed.

| Arm | Correct action | Kind | SOP hit | What is off |
|---|---|---|---|---|
| `full` | 95.0% (57/60) | 66.7% (40/60) | 100.0% (19/19) | everything on |
| `no_rerank` | 68.3% (41/60) | 61.7% (37/60) | 94.7% (18/19) | Qwen3-Reranker-4B off |
| `no_decide` | 93.3% (56/60) | 61.7% (37/60) | 100.0% (19/19) | GLiNER2.5-Decide off (keyword rules) |
| `no_ocr_fix` | 91.7% (55/60) | 66.7% (40/60) | 100.0% (19/19) | plain edit distance instead of slot-aware |
| `no_portal_rules` | 85.0% (51/60) | 60.0% (36/60) | 100.0% (19/19) | portal-state rules off |
| `decide_on_gloss` | 81.7% (49/60) | 66.7% (40/60) | 100.0% (19/19) | Decide also sees an English gloss |

What the ablation says, in plain terms (60 items, so one or two items is noise):

- **The reranker matters most.** Without it, 16 items that `full` gets right go wrong and none the other way: 95.0% falls to 68.3%. The SOP answerability gate depends on the rerank score; dense similarity alone is too flat to trust.
- **Portal-state rules help.** Without them 6 items are lost and none gained (95.0% to 85.0%): "assign nahi ho rahi" on a vehicle with an open work order is answered from the SOP instead of ticketed.
- **Decide barely changes the final action.** Without it the action accuracy is 56/60 against 57/60 with it (2 items lost, 1 gained: noise), because the rules fall back to planner and evidence when Decide is unsure. Decide does improve bug-versus-how-to labelling (40/60 against 37/60). Adding an English gloss did not help: 49/60, 8 items lost and none gained, mostly borderline bug-versus-how-to cases that flipped to a clarifying question or an SOP answer; an earlier run of the same arm scored 54/60, so treat it as "not better" rather than an exact cost.
- **Slot-aware plate matching shows no real effect on these 60 messages**, which contain almost no OCR-confusable plates (the two items where `no_ocr_fix` differs from `full`, e10 and e17, are planner and guard variation, not matching). A separate matcher-only test (all 1,200 seeded vehicles, five systematic corruptions, no SIE) shows it matters when a plate has two look-alike errors: 620 of 629 resolve directly against 0 with plain edit distance, which instead asks the sender to confirm (and offers the right plate) 624 times. Neither matcher produced a false accept. See `eval/results/latest/matcher_ablation.md`.
- **Remaining misses (3 of 60 in `full`):** e31 is the label conflict described below; e08 (a how-to on onboarding classified as a bug) and e14 (an access question where no ID is present, so the agent asks instead of ticketing) are classification and missing-entity errors on short Hinglish. Since the previous run, e23 (driver deactivation plus vehicle reassignment) is held for approval by a deterministic portal-write detector, and e17 and e41 are answered because the guard now overrules a benign "Controversial" on SOP-grounded text; that is a policy I chose after seeing those two misses, so those gains are development numbers like the rest.

Development numbers are optimistic; read them with the caveats below. Full tables, paired differences and every miss are in [`eval/results/latest/report.md`](eval/results/latest/report.md) and [`docs/eval.md`](docs/eval.md).

## Safety, as built

- Money and portal writes only run through an approver: the planner's tools are read-only and `ApprovalService.approve` is the only code that writes. A hold is created by rule R10/R11, also by code when the planner is down (invoice, reimbursement, penalty and deposit requests are detected deterministically).
- In chat, "approve" needs positive evidence: an approve word plus only politeness words and IDs. Negated, deferred, conditional or doubtful replies ("approve mat karo", "approve kal", "is it approved") change nothing and get a prompt asking for exactly "approve" or "reject". Only a reply that quotes the bot's own hold notice or that prompt, or names the action id, can decide; a reply naming another request decides nothing. The requester cannot approve their own request, holds expire after 72 hours, and the invoice amount is bound to the portal and re-checked at execution. Execution is exactly-once (one transaction plus an idempotency key).
- Approve and reject in the ops console, and `/media`, need `OPS_TOKEN` (header `X-Ops-Token`); the public default is refused. Set it in `.env` and restart the agent.
- Every outgoing text goes through the guard (Qwen3Guard plus language, PII, promise, ID-echo and grounding checks), including approval results and the fail-safe notice; a guard error fails closed. PII (Aadhaar, PAN, DL, phone, bank) is masked before logs, tickets and exports.

## Run it without Make

The same steps as "Setup" above, plus the eval, as plain commands:

```bash
uv sync
cp .env.example .env                        # set SIE_API_KEY (US-region key); optionally ANTHROPIC_API_KEY
SIE_FAKE=1 uv run pytest -q tests           # offline suite, no keys, no network
uv run python -m mocks.data.seed            # seed the mock Fleet Portal and ticketing
uv run python scripts/sie_warmup.py         # optional: wake the SIE models before a demo
bash scripts/dev.sh                         # mocks :8100, WhatsApp simulator :8090, agent :8000; UI at http://localhost:8000/ui
uv run python scripts/run_demo.py --speed 4 # replays samples/demo.json through the simulator, compares each incident to its expectation (faster than 4x can outrun SIE latency)
uv run python eval/run_eval.py --arm full   # 60 labelled messages, real SIE calls; then: uv run python eval/report.py
```

The UI (`/ui`) shows the chat mirror, the SIE trace per incident, the decision JSON, the approvals inbox and the ticket board, plus a toggle for the ablation arm. `samples/demo.json` holds nine demo cases (D1-D9: screenshot burst, Devanagari with a vehicle card, voice note, a known user error answered from an SOP, a held ₹18,500 invoice approved in chat, an unknown plate, a repeat report merged into an existing ticket, an English how-to, a prompt injection inside a screenshot).

## Closest product

The closest product is [Pylon](https://www.usepylon.com/): it ingests Slack, Teams, Discord, WhatsApp and email into one queue, triages with AI, lets humans approve replies and links to Linear, Jira and GitHub. Thena and Unthread are similar but Slack-first. Indian WhatsApp platforms (Gupshup, Haptik, Yellow.ai, Wati and others) aim at customer FAQ and sales. What GaadiDesk does that Pylon does not document:

- resolves Indian plates (standard, BH, temporary, legacy TS/OR/UA) and driver-partner ids against the operator's own portal with OCR- and speech-aware fuzzy matching and an explicit "no match";
- separates real bugs from flow confusion using portal state (for example "assign nahi ho rahi" on a vehicle with an open work order is expected behaviour: it answers with the SOP instead of ticketing);
- Hinglish, Devanagari and English in and out, from text, screenshots, PDFs and voice;
- routes to internal tech pods and merges repeat reports from different agents into one ticket;
- holds portal writes, not just payments, for an approver, with exactly-once execution;
- many field agents to one ops team, rather than B2B customer accounts.

Nothing in this comparison was tested against Pylon; it is read from their public documentation.

## Honest caveats

- **Everything is synthetic.** SOPs, messages, error codes, pod names and the portal data are invented. Voice notes are text-to-speech and screenshots are rendered by us, so OCR and ASR results are likely better than on real field photos and real accents.
- **The 60-message eval is a development set.** Rules, entity filters, thresholds and prompts were tuned while looking at those same 60 items. The numbers above are optimistic for unseen traffic; the blind held-out set above is the number to trust. A rule replay showed 26/30 on e01-e30 and 28/30 on e31-e60 (action accuracy), but by then I had already looked at all 60 items on the half of the set that was not used to pick one threshold set, which is not a substitute.
- **Label conflict.** Eval item e31 expects a quoted bare "6115" to trigger a confirmation question, while demo case D8 expects the same pattern to resolve through the quote and merge into the existing ticket. The code follows D8, so e31 counts as a miss.
- **Planner.** The runs here used `Qwen/Qwen3.8-27B-FP8` on SIE as the planner. The Claude path (`PLANNER_PROVIDER=anthropic`) is implemented but was never run, for lack of a key. If the planner fails or times out the rules act alone, with templates.
- **Guard policy.** Qwen3Guard flags some of our own harmless templates as "Controversial" (for example "send the vehicle number" as a PII category), and it rates correct how-to answers about BH-series vehicle registration "Non-violent Illegal Acts". For fixed template text only an explicit "Unsafe" or a missing verdict blocks. Planner free text passes a "Controversial" only if its categories are all PII or Non-violent Illegal Acts, it is an SOP answer with cited chunks, our own PII detector is clean, it has no money wording, link, promise, action claim or foreign ID, and every sentence is built from the cited SOP text (a lexical check, so it cannot catch a negated instruction). Any other category, "Unsafe" or an invalid or missing verdict never passes. If the guard is unreachable the fixed template is still sent and the record carries `guard.unavailable_template_sent`.
- **Module routing and bug-versus-how-to are the weakest link** (held-out kind 27/40, module 25/38; voice notes 2/5). Decide's module probabilities are diffuse on short Hinglish, so some incidents fall to the `pod-triage-humans` fallback. An offline cross-validated check (`eval/calibrate_thresholds.py`) found no threshold change that routes more without new wrong routes, so the thresholds were left alone; a better module signal is the likelier fix.
- **Not run against WhatsApp.** The channel is a simulator that speaks the Cloud API shapes. Meta's Groups API cannot join an existing large group; see [`docs/going-live.md`](docs/going-live.md) for the realistic options.
- **Latency.** About 14 SIE calls and about 296 credits per message on the held-out set (the planner is 72% of credits; the guard and PII models about 1.3%); p50 16 s and p95 22 s end to end in the eval, with cold-start spikes. Fine for a support queue, not for chat.
- **Demo replay.** On the last live replay of `samples/demo.json` 9 of 10 incidents matched their expectation exactly; the tenth (D5, the held invoice) took the right action but was labelled `flow_confusion` instead of `other`. The D3 voice line was reworded to "Assign nahi ho rahi" after Whisper heard the first version ("Assign page pe") as "Assign Page Pay" and Decide routed it to payouts, and its replay time was moved later so the question is sent before the answer arrives. Both are demo-sample choices, not agent changes.
- **Mock-only side effects.** Approved actions run against the mock portal. Money is never moved.

## Layout

```
app/        agent (pipeline, planner, trace), channels (Cloud API adapter), conversation (dedupe, bursts, threads),
            ingest (OCR/PDF/ASR/language/redaction), matching, kb (SOP index), policy (rules, guard, approvals), sie wrapper, ui
config/     modules.yaml (module -> pod), rules.yaml (thresholds), sie_models.yaml, approvers.yaml
mocks/      mock Fleet Portal and ticketing with seeded synthetic data
samples/    demo.json (D1-D9), eval_main.json (60 labelled messages) and labels
eval/       run_eval.py, metrics.py, report.py, replay_rules.py, results/latest
docs/       eval.md, going-live.md, privacy.md, conversation_api.md, interfaces.md
tools/      the WhatsApp simulator (our own)
```

Licence: Apache-2.0.
