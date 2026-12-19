# GaadiDesk: submission kit for Future AGI Hacks

What to submit to Future AGI Hacks (Geek Room x Future AGI), Track 04 "Customer support and experience", and what is still left to do.

- Deadline: 7 Jan 2027, 11:59 PM. Registration closes 31 Dec 2026, 11:59 PM IST. Build starts 20 Dec 2026. Round 1 is 9-10 Jan; the final round is 16 Jan.
- Sources: every number below names the file it comes from. Held-out numbers come from `eval/results/holdout/` (`report.md`, `metrics.json`, `baseline_llm.md`, `decider_ladder.md`): a blind set of 40 messages, run once on 9 Dec 2026. That set is spent: do not re-run it and do not tune on it.
- Slots: `[[LINK: ...]]` is a link to add. `[[FI: ...]]` is a Future AGI trace or eval result that does not exist yet. `[Team name]`, `[Your name]` and `[Your email]` are for the team. Search this file for `[[` and `[Your` before pasting anything.
- Names: write "the fleet company" and "Fleet Portal" only, in the form, the README, the video and the screenshots.
- The kit for the earlier event, never submitted, is kept for reference in `docs/archive/SUBMISSION-infer-a-thon.md`.

## 1. At a glance

| Field | Value |
|---|---|
| Project | GaadiDesk: a WhatsApp support-triage agent for the fleet company's Fleet Portal |
| Hackathon | Future AGI Hacks (Geek Room x Future AGI) |
| Track | Track 04: Customer support and experience |
| Team name | [Team name] |
| Members | [Your name] |
| Contact email | [Your email] |
| GitHub repo | [[LINK: GitHub repo]] (must be public) |
| Demo video | [[LINK: demo video]] (2-3 minutes; a new recording for this event is planned. The earlier recording is `docs/media/gaadidesk-demo.mp4`, script `docs/media/demo-script.md`.) |
| Licence | Apache-2.0 (`LICENSE`) |
| Data | All synthetic: messages, SOPs, portal data, error codes and pod names. Voice notes are text-to-speech; screenshots and PDFs were rendered by us. |

## 2. Submission checklist

| # | The guide asks for | Where it is | Status |
|---|---|---|---|
| 1 | Public GitHub repo with a clear README | `README.md` (problem, track, what the agent does alone and what needs a person, stack, hallucination paragraph, Future AGI section, setup) | README: draft done. Making the repo public: owner action. Link: [[LINK: GitHub repo]] |
| 2 | Setup steps another team could follow | `README.md`, section "Run it": `uv sync`, `make seed`, `make check` (offline, `SIE_FAKE=1`), `make dev` for the live stack, optional `FI_API_KEY` and `FI_SECRET_KEY` in `.env` | Done. To do: follow the steps once in a fresh clone before submitting |
| 3 | A 2-3 minute demo video | [[LINK: demo video]] | To do (owner action): record from a live `make dev` run, with the Future AGI trace and eval screens |
| 4 | Your track, your stack and the problem you solved | Section 1 above; `README.md` top sections | Done |
| 5 | Screenshots of your Future AGI traces and evals (bonus) | `README.md`, section "Tracing and evals with Future AGI": [[FI: trace screenshot]], [[FI: eval scores screenshot]], [[FI: before/after screenshot of the fix]] | To do (owner action): needs a Future AGI account, keys and a live run |
| 6 | One paragraph: how your agent avoids hallucinating | Section 5 below; the same text is in `README.md` | Done, except the slot [[FI: faithfulness pass rate on the development set]] |

## 3. Judging criteria and the evidence for each

### Real problem, real value (25%)

- The user: field agents of the fleet company who report Fleet Portal problems in one WhatsApp group, and the ops person who today reads every message, decides "bug or how-to?", looks up the vehicle and forwards it to the tech pod that owns it. See `README.md` (top) and `docs/going-live.md` (how it would connect to real WhatsApp).
- Messages are mixed language and mixed format. The held-out set has 17 Hinglish, 12 Devanagari and 11 English messages, and 5 screenshots, 5 PDFs and 5 voice notes (`eval/results/holdout/report.md`, accuracy by format and language).
- Honest limit: all data is synthetic, and the agent has not run on real WhatsApp (`README.md`, "Honest caveats").

### Works live (25%)

- One command starts the stack: `make dev` (WhatsApp simulator :8090, agent :8000, mock Fleet Portal and ticketing :8100). `make replay` plays the nine demo cases D1-D9 from `samples/demo.json` and prints OK or DIFF per incident.
- Every model call on the held-out run was a live SIE call: 545 calls for 40 messages, about 296 credits per message, latency p50 16.2 s and p95 22.1 s end to end (`eval/results/holdout/report.md`). No item needed an SIE fallback (same file, "Degraded items: none").
- The dashboard at `/ui` shows the chat mirror, the trace of every model call per incident, the decision JSON, the approvals inbox and the ticket board (`docs/media/screen-*.png`).
- To do: the new video, recorded from a live run, with no faked steps.

### Doesn't hallucinate (25%)

- Blind held-out set, full system against one LLM call deciding alone (`eval/results/holdout/baseline_llm.md`):
  - acted on a plate or ID that is not in Fleet Portal: 0 against 5;
  - false accepts (a wrong, unconfirmed or non-existent ID treated as matched): 0 against 5;
  - promises in the reply: 0 against 4;
  - plate/ID match: 86.4% (19/22) against 68.2% (15/22).
- The guard stopped 4 planner drafts on the held-out set: h20 and h23 promised "ho jayega", h35 was not in Devanagari for a Devanagari sender, h29 was rated "Controversial" and had a number not in the cited SOP (`eval/results/holdout/decider_ladder.md`, last table).
- On the development set, 6 Dec run, the promise check caught "ho jayega" drafts on e10 and e60 (`docs/eval.md`). The guard also made one known false positive there: on e13 its ID-echo check read our own payments ticket id PY-0142 as a plate and sent the safe template; ids the system generates are now exempt, and the fix is pinned by a test (`docs/eval.md`).
- Future AGI evals: [[FI: eval name, test set, score table]].

### Agent design (25%)

- Tools: a planner model (Qwen3.8-27B on SIE) with read-only tools proposes a plan through a strict `submit_plan` tool (`app/agent/planner.py`, `app/contracts/tools.py`).
- Planning with checks: a rule table (`config/rules.yaml`, R00-R16) accepts, overrides, holds or blocks the plan and records the rule id and the numbers behind it (`app/policy/rules.py`).
- Memory: messages that arrive together become one incident; a clarifying question keeps the thread open and the answer resumes it; repeat reports merge into the open ticket (R09); several reporters on one module in a short window become an incident (R15).
- Human approval where it matters: money and portal writes become a `PendingAction` that only a listed approver can approve, once (`app/policy/approvals.py`, `config/approvers.yaml`). On the held-out set: 0 holds missed and 0 holds that were not needed (`eval/results/holdout/metrics.json`, `money_unheld` and `spurious_holds`).
- Who decides, same 40 held-out messages (`eval/results/holdout/decider_ladder.md`): LLM alone 34/40; planner's own choice 35/40; rules alone 23/40 with 4 holds missed; rules + planner replayed on the stored evidence 36/40; full live system with the guard 32/40. The gap between the replay and the live run is the guard.

### Bonus: Future AGI tracing and evals (+10)

| The guide asks for | Where | Status |
|---|---|---|
| A trace of one full run, step by step | [[FI: trace screenshot of one incident, e.g. demo case D1]] | To do |
| Evals on a small test set, with scores | [[FI: eval scores on the 60-message development set]] | To do |
| One thing fixed because a trace or eval showed it was wrong | [[FI: what the trace or eval showed, the change, before and after scores]] | To do |

## 4. Track 04 questions

### How often does it resolve the issue without a human?

On the blind held-out set every one of the 40 messages got a decision with no person in the loop: the full system has no missing records and no errors (`eval/results/holdout/baseline_llm.md`, summary table). It took the labelled action on 32 of 40 (80.0%, Wilson 95% CI 65-90; `eval/results/holdout/report.md`).

A person is involved only where the design puts one:

- A real bug goes to the owning tech pod as a ticket, because a person has to fix the portal. The triage itself (which vehicle, which module, which pod, is it a repeat) is done by the agent.
- Money and portal writes wait for an approver: 0 holds missed and 0 holds that were not needed (`eval/results/holdout/metrics.json`).
- How-to questions are answered from an SOP with no person. Where an SOP applied, the right SOP was top-1 or cited 13 of 13 times (`eval/results/holdout/report.md`). The guard sent 4 correct SOP drafts to ops instead of sending them (h20, h23, h29, h35; `eval/results/holdout/decider_ladder.md`), which costs answers without a human and is deliberate.

Of the 8 misses, 3 asked the sender a question (h05, h22, h36) and 5 went to ops as tickets (h20, h23, h29, h35 after the guard, h37 classified as a bug) (`eval/results/holdout/report.md`). None acted on a wrong vehicle or driver.

### What happens when it doesn't know the answer?

It says so, and asks or hands off. It does not guess.

- It cannot find the vehicle or driver: below the match threshold it returns `no_match` (rule R02) or `ambiguous` (R03) and asks the sender. Example h22: Whisper heard a spoken plate as `MH000004`, which is not in Fleet Portal, so the agent asked (`eval/results/holdout/report.md`).
- There is no ID in the message: it asks for one (R01, h05).
- It cannot tell bug from how-to: it asks one question (R04, h36: flow_confusion 0.46 against bug 0.25).
- No SOP passage scores high enough: it hands the case to ops (R07).
- The draft reply fails the guard, or the guard gives an error or no verdict: it sends a fixed safe template and escalates to ops (R12, R13).

The comparison: one LLM call deciding alone, with all 15 SOPs in its prompt, cannot say "no match". It ticketed or answered naming 5 plates or IDs that are not in Fleet Portal (h01, h03, h14, h34, h39) and wrote 4 promises (`eval/results/holdout/baseline_llm.md`). It picked the labelled action more often, 85.0% (34/40) against our 80.0% (32/40); our system traded those points for 0 actions on unknown IDs and 0 promises.

## 5. How GaadiDesk avoids hallucinating (ready to paste)

```text
GaadiDesk lets the language model propose and makes code decide. Every plate or driver ID is matched against the Fleet Portal with a confidence score; below the threshold the matcher returns no_match or ambiguous and the agent asks the sender, so it never acts on a guessed vehicle. A declarative rule table (config/rules.yaml, R00-R16) checks the planner's proposal against the evidence and the portal state, and can override it, hold it or turn it into a question. How-to answers come only from retrieved SOP passages and cite them. Every outgoing message passes a reply guard (Qwen3Guard plus our own language, PII, promise, ID-echo and grounding checks), which fails an answer that names an SOP it did not cite or a number that is not in the cited text or the evidence. A guard error or an empty verdict counts as a failure: the agent sends a fixed safe template and hands the case to ops. Anything that moves money or writes to the portal is held for a listed approver and is never executed by the model. On a blind 40-message held-out set, run once, the full system acted on 0 plates or IDs that are not in the portal and sent 0 promises, against 5 and 4 for one LLM call deciding alone. That single call picked the labelled action slightly more often (85.0% against our 80.0%), but each of our 8 misses asked a question or handed the case to ops. A Future AGI faithfulness eval of the replies scored [[FI: faithfulness pass rate on the development set]].
```

Sources: `eval/results/holdout/baseline_llm.md` (0 against 5, 0 against 4, 85.0% and 80.0%) and `eval/results/holdout/report.md` (8 misses).

## 6. Disclosure (optional; the owner decides whether to use it)

```text
The base GaadiDesk system was built in early December 2026 for another hackathon and was not submitted there. For Future AGI Hacks we added the Future AGI tracing and evaluation layer, the fix that a trace or eval showed was needed, and a new demo. The blind held-out results quoted here are from a single run on 9 Dec 2026 and were not re-run or tuned on.
```

## 7. Owner actions, in date order

1. Now: ask the organisers whether a project started before 20 Dec is allowed, and decide whether to use the disclosure in section 6.
2. By 31 Dec 2026, 11:59 PM IST (earlier is safer): register at spaces.geekroom.co.in/hackathons/future-agi-hacks (team name, members).
3. From 20 Dec: create a Future AGI account and project; put `FI_API_KEY` and `FI_SECRET_KEY` in `.env` only, never in the repo.
4. Run the stack live (`make seed`, `make warmup`, `make dev`, `make replay`) with tracing on. Screenshot one full trace step by step.
5. Run the Future AGI evals on the 60-message development set. Screenshot the scores. Pick one item the trace or eval shows is wrong, fix it, re-run the same items and screenshot before and after. Do not use the held-out set for this.
6. Fill every `[[FI: ...]]` slot in this file and in `README.md`, and save the screenshots under `docs/media/`.
7. Confirm the `AGENTS.md` hackathon line (it still names the old event; it is a project instruction file, so the owner edits it).
8. Record the 2-3 minute video from a live run: the problem, three cases live, the Future AGI trace, the eval scores, the fix, and the hallucination story. Upload it (unlisted YouTube or a view-only link) and check it plays when logged out. Fill `[[LINK: demo video]]`.
9. Make the repo public. Check `.env` is not committed and that the pass image and the participant guide are not in the repo (both are in `.gitignore`). Follow the README setup in a fresh clone. Fill `[[LINK: GitHub repo]]`.
10. Submit a few days before 7 Jan 2027, 11:59 PM. Save a copy of what you submitted.
11. Round 1 is 9-10 Jan; the final round is 16 Jan.

## 8. Slots left in this file

- Links: `[[LINK: GitHub repo]]`, `[[LINK: demo video]]`
- Future AGI: `[[FI: trace screenshot]]`, `[[FI: eval scores screenshot]]`, `[[FI: before/after screenshot of the fix]]`, `[[FI: faithfulness pass rate on the development set]]`, `[[FI: eval name, test set, score table]]`, `[[FI: trace screenshot of one incident, e.g. demo case D1]]`, `[[FI: eval scores on the 60-message development set]]`, `[[FI: what the trace or eval showed, the change, before and after scores]]`
- Team: `[Team name]`, `[Your name]`, `[Your email]`
