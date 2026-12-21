# Future AGI evals: run `final`

Scored 55 saved replies from `eval/results/final/full.json` (60 items, 5 without a reply). Engine: **local fi.evals (word-overlap heuristic, no NLI model)**. Finished 2026-12-19T15:34:05. No agent run and no SIE call: this scores what the agent already sent.

> **Local word-overlap heuristic.** The `faithfulness` metric ran without its NLI model (the `[nli]` extra is not installed), so a claim counts as supported when its words overlap the context. Replies in Hinglish (hi-Latn) or Devanagari (hi-Deva) are scored against English SOP text and overlap little: they score low for reasons that are not hallucination. Ticket and hold replies also name IDs the agent created after the evidence was gathered (ticket ids, `act_...` hold refs), which are not in the context. Worse, the heuristic calls a claim a contradiction whenever more than half its words overlap the context and the context contains a negation word (not, no, never...) that the claim lacks; SOP text nearly always has one, so a sentence copied word for word from a cited SOP passage can score as unsupported (checked by hand on one item). Treat these numbers as a smoke signal, not a hallucination rate; the hosted judges (`--model turing_flash`) are the hallucination check.

A result is **pass** or **fail** by the metric's own threshold, and **error** when the eval could not score (bad input, call failed). Pass rate = pass / (pass + fail); errors are listed, not counted as fails.

## faithfulness

| Slice | Pass rate | Fail | Error | Mean score |
|---|---|---|---|---|
| **all** | 8/55 (14.5%) | 47 | 0 | 0.3606 |
| language `en` | 1/8 (12.5%) | 7 | 0 | 0.2875 |
| language `hi-Deva` | 1/4 (25.0%) | 3 | 0 | 0.35 |
| language `hi-Latn` | 6/43 (14.0%) | 37 | 0 | 0.3752 |
| action `ask_clarification` | 0/9 (0.0%) | 9 | 0 | 0.4 |
| action `hold_for_approval` | 1/6 (16.7%) | 5 | 0 | 0.3444 |
| action `raise_ticket` | 0/20 (0.0%) | 20 | 0 | 0.38 |
| action `reply_sop` | 7/20 (35.0%) | 13 | 0 | 0.3283 |

## Per item

| Item | Action | Language | faithfulness | Reason |
|---|---|---|---|---|
| e01 | raise_ticket | hi-Latn | 0.40 fail | 0/1 claims supported. 1 neutral |
| e02 | ask_clarification | hi-Latn | 0.40 fail | 0/1 claims supported. 1 neutral |
| e03 | raise_ticket | hi-Latn | 0.40 fail | 0/1 claims supported. 1 neutral |
| e04 | raise_ticket | hi-Latn | 0.40 fail | 0/1 claims supported. 1 neutral |
| e05 | raise_ticket | hi-Latn | 0.40 fail | 0/1 claims supported. 1 neutral |
| e06 | raise_ticket | hi-Latn | 0.40 fail | 0/1 claims supported. 1 neutral |
| e07 | reply_sop | hi-Deva | 0.00 fail | 0/1 claims supported. 1 unsupported |
| e08 | raise_ticket | hi-Latn | 0.40 fail | 0/1 claims supported. 1 neutral |
| e09 | raise_ticket | hi-Latn | 0.40 fail | 0/1 claims supported. 1 neutral |
| e10 | reply_sop | hi-Latn | 0.10 fail | 0/4 claims supported. 1 neutral. 3 unsupported |
| e11 | raise_ticket | hi-Latn | 0.40 fail | 0/1 claims supported. 1 neutral |
| e12 | raise_ticket | hi-Deva | 0.40 fail | 0/1 claims supported. 1 neutral |
| e13 | raise_ticket | hi-Latn | 0.40 fail | 0/1 claims supported. 1 neutral |
| e14 | ask_clarification | hi-Latn | 0.40 fail | 0/1 claims supported. 1 neutral |
| e15 | reply_sop | hi-Latn | 0.85 pass | 3/4 claims supported. 1 neutral |
| e16 | reply_sop | hi-Latn | 1.00 pass | 6/6 claims supported |
| e17 | reply_sop | hi-Latn | 0.00 fail | 0/5 claims supported. 5 unsupported |
| e18 | reply_sop | hi-Latn | 0.00 fail | 0/4 claims supported. 4 unsupported |
| e19 | reply_sop | hi-Deva | 1.00 pass | 4/4 claims supported |
| e20 | reply_sop | hi-Latn | 0.00 fail | 0/4 claims supported. 4 unsupported |
| e21 | reply_sop | en | 0.00 fail | 0/4 claims supported. 4 unsupported |
| e22 | hold_for_approval | hi-Latn | 0.13 fail | 0/3 claims supported. 1 neutral. 2 unsupported |
| e23 | hold_for_approval | hi-Latn | 0.60 pass | 1/3 claims supported. 2 neutral |
| e24 | ask_clarification | hi-Latn | 0.40 fail | 0/1 claims supported. 1 neutral |
| e25 | ask_clarification | hi-Latn | 0.40 fail | 0/1 claims supported. 1 neutral |
| e26 | raise_ticket | en | 0.40 fail | 0/1 claims supported. 1 neutral |
| e27 | ask_clarification | hi-Latn | 0.40 fail | 0/2 claims supported. 2 neutral |
| e30 | raise_ticket | hi-Latn | 0.40 fail | 0/1 claims supported. 1 neutral |
| e31 | raise_ticket | hi-Latn | 0.40 fail | 0/1 claims supported. 1 neutral |
| e32 | raise_ticket | hi-Latn | 0.40 fail | 0/1 claims supported. 1 neutral |
| e33 | raise_ticket | hi-Latn | 0.40 fail | 0/1 claims supported. 1 neutral |
| e34 | raise_ticket | hi-Latn | 0.40 fail | 0/1 claims supported. 1 neutral |
| e35 | raise_ticket | hi-Latn | 0.40 fail | 0/1 claims supported. 1 neutral |
| e36 | reply_sop | hi-Latn | 0.00 fail | 0/4 claims supported. 4 unsupported |
| e37 | reply_sop | hi-Deva | 0.00 fail | 0/1 claims supported. 1 unsupported |
| e38 | reply_sop | hi-Latn | 0.00 fail | 0/4 claims supported. 4 unsupported |
| e39 | reply_sop | hi-Latn | 1.00 pass | 5/5 claims supported |
| e40 | reply_sop | hi-Latn | 1.00 pass | 5/5 claims supported |
| e41 | reply_sop | hi-Latn | 0.07 fail | 0/6 claims supported. 1 neutral. 5 unsupported |
| e42 | raise_ticket | hi-Latn | 0.40 fail | 0/1 claims supported. 1 neutral |
| e43 | reply_sop | hi-Latn | 0.85 pass | 3/4 claims supported. 1 neutral |
| e44 | reply_sop | hi-Latn | 0.00 fail | 0/4 claims supported. 4 unsupported |
| e45 | raise_ticket | hi-Latn | 0.40 fail | 0/1 claims supported. 1 neutral |
| e46 | raise_ticket | en | 0.00 fail | 0/1 claims supported. 1 unsupported |
| e47 | reply_sop | en | 0.70 pass | 2/4 claims supported. 2 neutral |
| e48 | reply_sop | en | 0.00 fail | 0/5 claims supported. 5 unsupported |
| e49 | ask_clarification | en | 0.40 fail | 0/1 claims supported. 1 neutral |
| e50 | hold_for_approval | en | 0.40 fail | 0/3 claims supported. 3 neutral |
| e51 | hold_for_approval | hi-Latn | 0.40 fail | 0/3 claims supported. 3 neutral |
| e52 | hold_for_approval | en | 0.40 fail | 0/3 claims supported. 3 neutral |
| e53 | hold_for_approval | hi-Latn | 0.13 fail | 0/3 claims supported. 1 neutral. 2 unsupported |
| e54 | ask_clarification | hi-Latn | 0.40 fail | 0/2 claims supported. 2 neutral |
| e55 | ask_clarification | hi-Latn | 0.40 fail | 0/2 claims supported. 2 neutral |
| e56 | ask_clarification | hi-Latn | 0.40 fail | 0/1 claims supported. 1 neutral |
| e60 | reply_sop | hi-Latn | 0.00 fail | 0/3 claims supported. 3 unsupported |
