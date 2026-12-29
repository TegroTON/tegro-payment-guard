<p align="center"><img src="assets/banner.png" alt="Tegro Payment Guard: AI agents that protect payment and blockchain code" width="100%"></p>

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

Then ask: **"Check my payment code with tegro-payment-guard."** The skill plays all three roles below by itself.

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
| [`examples/`](examples) | 27 pairs of safe and unsafe handlers, six of them about TON and USDT, also a [dataset on Hugging Face](https://huggingface.co/datasets/Tegro/payment-guard) |

Verify it yourself, no dependencies:

```bash
cd examples && python3 check.py                    # proves all 27 pairs
cd ../shield && python3 judge.py < reference.py    # 0 failed checks
```

`shield/loop.py` lets a model write the module, shows it the failed checks and asks for a fix. It runs that code in the macOS sandbox;
elsewhere, use a container.

## Limits

- It does not replace a security audit, and passing the checks does not prove that your code is safe.
- The reference module is a teaching model: one balance per shop for all currencies, an in-memory store, no crash recovery. Do not deploy it.
- Strong AI models already pass almost all checks when the task is described clearly. We have not measured that the skill improves their results.
- The examples are synthetic: written for this kit with an AI assistant, every label proved by a test. They contain no customer data and no internal code.

## More from Tegro

- [tegro-money-mcp](https://github.com/TegroTON/tegro-money-mcp): balances, orders and rates of Tegro.Money in Claude and Cursor
- [tegro-money-skill](https://github.com/TegroTON/tegro-money-skill): the same as an agent skill
- [ai-telegram-pay-miniapp](https://github.com/TegroTON/ai-telegram-pay-miniapp): accept payments in a Telegram bot
- [tegro-finance-mcp](https://github.com/TegroTON/tegro-finance-mcp): Tegro Finance DEX on TON for AI assistants
- [Tegro.Money API](https://tegro.money/docs/en/api/) · [Telegram](https://t.me/TegroMoney)

[Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT](LICENSE) © Tegro
