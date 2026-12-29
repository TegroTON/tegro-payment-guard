# Changelog

The examples here and the [dataset on Hugging Face](https://huggingface.co/datasets/Tegro/payment-guard) change together.

## 0.2.0 - 2026-12-29
- Skill: a question about payouts whose answer got lost.
- Examples: `examples/payout`, a runnable payout with SQLite, a lost answer and reconciliation. The dataset did not change.
- Pilot: 24 reviews with and without the skill. No measurable benefit on 12 short tasks; all answers are published.

## 0.1.5 - 2026-12-29
- Checks: withdrawals and refunds must reach the right recipient with the right amounts. Before, only the total was compared.
- Examples: published ids stay the same when pairs are added. Late TON and USDT payments are also checked for the order status. The data did not change.
- `shield/loop.py` runs from any folder and creates `runs/` before it asks the model.

## 0.1.4 - 2026-12-29
- Checks: a crash or an undocumented answer now always fails. Before, a handler that crashed instead of refusing passed some security checks. `shield/test_judge.py` tests the checks themselves.
- Task: says how to refuse, and that a refused request changes nothing.
- Skill: separate rules for the precision of a transfer, of the balance and for the remainder.
- README: a worked example with a real auditor report, and what each request to the skill gives.

## 0.1.3 - 2026-12-29
- TON and USDT examples: a transfer that arrives after the order has expired still pays it, as in the reference module.
- README says how the examples were made.

## 0.1.2 - 2026-12-29
- Examples: six pairs about TON and USDT deposits, 27 pairs in total. Ids of the older rows did not change.
- Dataset: new column `same_code_as` marks rows with repeated code.

## 0.1.1 - 2026-12-29
- One install command for Codex, Claude Code, Cursor and Gemini CLI. The skill describes the three roles.

## 0.1.0 - 2026-12-29
- First release: the skill, three agents, 45 checks, 21 pairs of examples.
