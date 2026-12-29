<p align="center"><img src="assets/banner.png" alt="Tegro Payment Guard: open-source toolkit for reviewing payment code" width="100%"></p>

# Tegro Payment Guard

[![CI](https://github.com/TegroTON/tegro-payment-guard/actions/workflows/ci.yml/badge.svg)](https://github.com/TegroTON/tegro-payment-guard/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Hugging Face](https://img.shields.io/badge/Hugging%20Face-dataset-ffcc4d.svg)](https://huggingface.co/datasets/Tegro/payment-guard)
[![Tegro.Money](https://img.shields.io/badge/by-Tegro.Money-1a6dff.svg)](https://tegro.money)

What we learned about protecting payments at [Tegro.Money](https://tegro.money), as a free kit for developers and their AI assistants:
**one skill, three agents and 45 automated checks** for code that accepts payments in ordinary money, TON and USDT.

## Quick start

Works with **Codex, Claude Code, Cursor, Gemini CLI** and other assistants that support the open [Agent Skills](https://agentskills.io) format:

```bash
npx skills add TegroTON/tegro-payment-guard
```

Then ask for what you need:

| You write | You get |
|---|---|
| **"Check my payment code with tegro-payment-guard"** | A report: severity, file and line, what an outsider can do, the smallest fix. Nothing is changed |
| **"Fix the confirmed findings and prove them with tests"** | Tests for each finding, the smallest fixes, all payment tests run again |

<details>
<summary><b>Separate agents in Claude Code</b></summary>

The plugin installs the skill and the agents together:

```
/plugin marketplace add TegroTON/tegro-payment-guard
/plugin install tegro-payment-guard@tegro
```
</details>

<details>
<summary><b>By hand, any assistant</b></summary>

Give it the file [`SKILL.md`](skills/tegro-payment-guard/SKILL.md), or copy its folder to `.agents/skills/` in your project.
</details>

## Example: one payment, two webhooks

A teaching example. Payment providers repeat a webhook until they get an answer, so the same payment can arrive twice.

**1. The code**, end of [`webhook.py`](examples/demo/webhook.py):

```python
    store.set_status(order["id"], "paid")
    store.credit(order["shop"], order["amount"])
```

**2. The auditor**, first of its four findings ([full report](examples/demo/audit.md)):

> **Critical | webhook.py:18-19 | One payment can be credited several times.** Nothing checks whether the order is already paid.

**3. The fix**: change the status in one conditional write, credit only if it changed, and save both in one database transaction.

```python
    with store.transaction():
        if store.claim(order["id"], "pending", "paid"):
            store.credit(order["shop"], order["amount"])
```

**4. The proof**: `python3 examples/demo/run.py`, also run by [CI](https://github.com/TegroTON/tegro-payment-guard/actions/workflows/ci.yml) on every change.

```
One payment of 100.00 USD, the webhook arrives twice
before: 200.00 credited
after:  100.00 credited
after, with a crash between the two writes and a retry: 100.00 credited
```

## Example: the payout was sent, the answer got lost

The shop has 100 and pays out 30. The provider pays, but the shop gets a timeout. Was it paid? Sending again can pay twice, returning the money to the balance can too.

The [example](examples/payout/payout.py) saves the payout with a permanent id and reserves the money before sending, then asks the provider by that id. `python3 examples/payout/run.py`:

```
answer lost                                available  70, reserved 30, paid by provider 30
the same request again                     available  70, reserved 30, paid by provider 30
restart, provider says: unknown            available  70, reserved 30, paid by provider 30
provider says: paid                        available  70, reserved  0, paid by provider 30
asked again                                available  70, reserved  0, paid by provider 30
```

The provider here is a local stand-in. It pays one id at most once, refuses other data for a used id and tells the truth about the status; "unknown" means "ask later". Check that your provider promises the same.

## Three agents

In Claude Code they can run as separate agents; elsewhere the skill goes through the roles one by one.

| Agent | What it does | Can change |
|---|---|---|
| [Auditor](agents/tegro-payment-auditor.md) | Finds where money or an order status can go wrong | Nothing |
| [Tester](agents/tegro-payment-tester.md) | Proves each finding with a test | Test files |
| [Fixer](agents/tegro-payment-fixer.md) | Makes the smallest fix and repeats the tests, up to four rounds | Your code; never commits or deploys |

## What it looks for

| Area | Examples |
|---|---|
| Who is speaking | forged or empty signature, an account without a key, an order of another shop |
| How much | underpayment, wrong currency, negative amount, unpaid fee, test mode |
| Twice or late | repeated webhook, two withdrawals at once, a late `expired`, repeated refunds |
| Blockchain | fake USDT, wrong wallet, failed or unconfirmed transaction, wrong decimals |

## What is inside

| Folder | Contents |
|---|---|
| [`skills/`](skills/tegro-payment-guard/SKILL.md) | The questions to ask of any code that moves money |
| [`agents/`](agents) | The three roles as separate Claude Code agents |
| [`shield/`](shield) | [Task](shield/spec.md), [45 checks](shield/judge.py) and a [reference module](shield/reference.py) that passes them |
| [`experiments/`](experiments/skill-effect) | A pilot: does the skill help a model to review code? |
| [`examples/`](examples) | 27 pairs of safe and unsafe handlers, six of them about TON and USDT, also a [dataset on Hugging Face](https://huggingface.co/datasets/Tegro/payment-guard) |

Verify it yourself, no dependencies:

```bash
cd examples && python3 check.py                    # proves all 27 pairs
cd ../shield && python3 judge.py < reference.py    # 0 failed checks
python3 test_judge.py                              # broken code never gets a green check
```

`shield/loop.py` lets a model write the module, shows it the failed checks and asks for a fix. It runs that code in the macOS sandbox;
elsewhere, use a container.

## Limits

- It does not replace a security audit, and passing the checks does not prove that your code is safe.
- The reference module is a teaching model: one balance per shop for all currencies, an in-memory store, no crash recovery. Do not deploy it.
- Strong AI models already do well on short, clearly described code. In our [pilot](experiments/skill-effect) of 12 review tasks Claude Sonnet 5.6 found all six defects without a false alarm both with and without the skill, so we have no proof that the skill improves results.
- The examples are synthetic: written for this kit with an AI assistant, every label proved by a test. They contain no customer data and no internal code.

## More from Tegro

- [tegro-money-mcp](https://github.com/TegroTON/tegro-money-mcp): balances, orders and rates of Tegro.Money in Claude and Cursor
- [tegro-money-skill](https://github.com/TegroTON/tegro-money-skill): the same as an agent skill
- [ai-telegram-pay-miniapp](https://github.com/TegroTON/ai-telegram-pay-miniapp): accept payments in a Telegram bot
- [tegro-finance-mcp](https://github.com/TegroTON/tegro-finance-mcp): Tegro Finance DEX on TON for AI assistants
- [Tegro.Money API](https://tegro.money/docs/en/api/) · [Telegram](https://t.me/TegroMoney)

[Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT](LICENSE) © Tegro
