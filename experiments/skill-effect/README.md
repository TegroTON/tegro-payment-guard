# Does the skill help a model to review payment code?

A small pilot. This page, the tasks, the expected answers and the scoring were committed before the first run.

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
