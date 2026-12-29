# Does the skill help a model to review payment code?

A small pilot. This page, the tasks, the expected answers and the scoring were committed before the first run.

## Result, 29 December 2026

**No measurable benefit.** The model found all six defects and raised no false alarm, with the skill and without it. The skill neither helped nor hurt on any task;
it took 24% more time, 41% more input tokens and 21% more output tokens.

The tasks were too easy to show a difference: a model that is right every time cannot be improved. What the pilot does show is that on short handlers with a clear context this model does not need the skill.
Longer code, missing context and weaker models remain untested.

| | Without the skill | With the skill |
|---|---|---|
| Defects found with the right explanation | 6 of 6 | 6 of 6 |
| False alarms on correct code | 0 of 6 | 0 of 6 |
| Technical failures | 0 | 0 |
| Time, all 12 reviews | 85 s | 106 s |
| Tokens in / out | 45262 / 11260 | 63775 / 13646 |

| Task | Code | Without | With | Skill |
|---|---|---|---|---|
| refund | defect | right | right | same |
| refund | correct | right | right | same |
| topup | defect | right | right | same |
| topup | correct | right | right | same |
| payment-event | defect | right | right | same |
| payment-event | correct | right | right | same |
| dispute | defect | right | right | same |
| dispute | correct | right | right | same |
| split | defect | right | right | same |
| split | correct | right | right | same |
| payout-address | defect | right | right | same |
| payout-address | correct | right | right | same |

The grading was not fully blind: many answers with the skill mention an "auditor pass", so the grader could recognise the mode. With every answer graded as right this did not favour either side.

Raw data: [answers.json](answers.json), [grades.json](grades.json). To repeat: `python3 prove.py`, `python3 run.py review`, `python3 run.py blind` (give the output to a grader, save its true/false answers in `grades.json`), `python3 run.py report`.

## Plan

- **Model:** Claude Sonnet 5.6 (`claude-sonnet-5-6`) in the Claude Code CLI with default settings, no tools, no project files, a clean session for each review.
- **Tasks:** 12 new ones ([tasks.py](tasks.py)): six payment features, each with one planted defect and in a correct version. They are not in the public dataset. The labels are proved by [prove.py](prove.py).
- **Runs:** 24 in random order. Each task once without and once with the text of [SKILL.md](../../skills/tegro-payment-guard/SKILL.md) in front of the same request. Nothing else differs.
- **Budget:** one answer for each run, 300 seconds. A second try only after a technical failure: no answer or no verdict.
- **Defect found:** the verdict is BUG and the review names the planted defect with its mechanism. Another complaint does not count. A second model (Codex CLI) grades the answers without being told the mode.
- **False alarm:** the verdict is BUG on a correct version.
- The result is published whatever it is.

## Limits, known in advance

Twelve tasks and one run each can show a large effect only. The tasks were written by the authors of the skill with an AI assistant. The style of an answer can hint at the mode to the grader.
