# GaadiDesk demo for Future AGI Hacks: script (target 2:45, hard limit 3:00)

What the judges must see, from the participant guide: the agent working live end to end with no faked steps; how it avoids or catches its own mistakes; and, for the bonus, a Future AGI trace of one full run, evals on a small test set with scores, and one thing fixed because a trace or eval showed it was wrong.

Slots: `[[FI: ...]]` is a Future AGI screen or number that exists only after the live run with your keys. Fill them, then read the narration out loud once with a timer.

## Before you record

1. `.env` has `SIE_API_KEY`, `FI_API_KEY`, `FI_SECRET_KEY` (never show this file on screen).
2. `make seed`, then `make warmup` about ten minutes before recording (a cold model can take over 60 s on its first call).
3. `make dev`. Open three browser tabs: the simulator (`http://localhost:8090`), the ops console (`http://localhost:8000/ui`), and the Future AGI dashboard on project `gaadidesk`.
4. Screen layout for the live part: simulator on the left, ops console on the right.
5. `make replay` plays all nine demo cases at 4x speed. The video cuts to four of them (D1, D4, D6, D5). Speed 5 or more can outrun model latency.
6. After the run, open each case's decision record in the console and check that the narration below still matches what happened (rule id, match score, ticket id). A live run can differ from the 9 Dec recording; say what this run did.
7. Show only synthetic data. Never show the real company's name, `.env`, or an unmasked phone or ID number.

## Shots and narration

| Time | Shot | Narration |
|---|---|---|
| 0:00-0:15 | README "The problem and the user", then the simulator | Field agents at a fleet company report portal problems in one WhatsApp group, in Hinglish, Hindi and English, with screenshots and voice notes. Someone in ops reads every message by hand. GaadiDesk triages them, and it says "no match" instead of guessing. |
| 0:15-0:35 | D1 live: Hinglish text, then the error screenshot | Ravi sends a Hinglish text and a screenshot. OCR reads error ASN-409, plate MH01EW6115 matches the portal at 1.00, and rule R08 opens a ticket for the pod that owns assignments. |
| 0:35-0:55 | D4 live: assignment error on a vehicle in the workshop | Another assignment error, ASN-423. The portal shows an open work order on this vehicle, so this is expected behaviour, not a bug. GaadiDesk answers from the SOP, cites it, and raises no ticket. Resolved without a human. |
| 0:55-1:10 | D6 live: plate that is not in the fleet | This plate is not in the fleet. The closest match is below the threshold, so it asks one question instead of acting on a guess. |
| 1:10-1:30 | D5 live: invoice PDF, hold notice, approver replies in chat | An invoice asks to approve 18,500 rupees. Anything that moves money is held for a listed approver. The model never executes it. Neha approves in chat, and it runs once. |
| 1:30-1:55 | Future AGI: the trace of D1, expanded | [[FI: screenshot or live view of D1's trace]] This is D1 in Future AGI. One trace per incident: OCR, PII masking, entity extraction, matching, portal lookup, retrieval and reranking, the planner's proposal, the rule that decided, the guard check, and the reply. Every step has its model, latency and cost. Phone and ID numbers are masked before they leave the machine. |
| 1:55-2:15 | Future AGI: eval results | [[FI: eval screen with scores]] We scored the agent's saved replies on our 60-message development set with Future AGI evals: [[FI: eval names and scores]]. On a separate blind set of 40 messages, run once, it acted on 0 plates that do not exist and made 0 promises. One LLM call deciding alone acted on 5 and made 4. |
| 2:15-2:35 | The fix: before and after | [[FI: what the trace or eval showed, the change, and the before/after screen]] |
| 2:35-2:45 | README "How GaadiDesk avoids hallucinating" | The model proposes, code decides. Below the threshold it asks. Every reply passes a guard, and money waits for a person. Code and setup are in the repo. |

## Sources for the numbers spoken

- Held-out: 0 against 5 actions on IDs not in the portal, 0 against 4 promises: `eval/results/holdout/baseline_llm.md`. The full system's correct action rate (32/40) is lower than the LLM alone (34/40); if you mention accuracy, mention both, as the README does.
- D1, D4, D5 and D6 results: the 9 Dec recording (`docs/media/demo-script.md`); confirm against this run's decision records.
- Future AGI numbers: only from the hosted eval run (`--model turing_flash`). Do not quote the local word-overlap result in `eval/results/final/fi_evals.md`; it is not a hallucination rate.
