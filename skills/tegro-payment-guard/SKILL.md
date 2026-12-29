---
name: tegro-payment-guard
description: Review or write code that accepts payments - webhooks, crypto deposits (TON, USDT), balances, withdrawals, refunds, order APIs. Use before merging or releasing anything that changes a balance or an order status.
license: MIT
---
# Tegro Payment Guard

Payment code rarely fails on syntax. It fails when a correct-looking request arrives twice, late, from the wrong party or for the wrong amount.
Go through every handler that can change a balance or an order status and answer the questions below with a line of code, not with an assumption.

## 1. Who is speaking
- Is the signature checked before anything else, in constant time, and is an absent or empty signature refused?
- Is an **empty secret** refused? A new account without a key must not be signable by anyone.
- Does the signature cover every field you use, with a separator between fields? ("7"+"150" equals "71"+"50".)
- Does the order belong to the shop that signed or logged in?
- Does the "thank you" page only read the status? It must never set it.

## 2. How much, and of what
- Compare received amount **and** currency with your own order, never with the request.
- Money is Decimal or integer units, never float. In requests refuse zero, negative, NaN, Infinity and more decimals than the currency has (USD 2, TON 9, USDT on TON 6).
- Is the fee inside the same balance check as the amount?
- Compare statuses with `==`. "unsuccessful" contains "success".
- Does a test-mode event stop before it touches a real order?

## 3. Twice, late, at the same moment
- Change status with one conditional write (`UPDATE ... WHERE id = ? AND status = 'pending'`) and credit only if a row changed, in the same database transaction. Read-then-write is a race.
- Take money with `UPDATE ... WHERE balance >= ?`.
- Late events: `expired` must not undo `paid`; a real payment after `expired` must not be lost.
- Idempotency key = shop + key + parameters. Same key with other parameters is an error, not the old order.
- A payout timed out after it was sent: which saved id tells you the result, and what stops a second debit or a second payout? Save the operation with a permanent id and reserve the money before sending. Ask the provider by that id and finish only on a confirmed result. "Unknown" is not "failed": keep the reserve, send nothing new.
- Sum of all refunds <= order amount. If a later step refuses, undo the earlier one.

## 4. Blockchain
- Token identity is the **contract (jetton master) address**. Name and symbol are free text anyone can set.
- Check destination wallet, transaction success and asset kind before reading the amount.
- Three separate decisions, each written down:
  1. **Incoming transfer**: read the integer amount with the decimals of that asset (TON 9, USDT on TON 6) and compare it with the order before any rounding.
  2. **Balance**: how many decimals it keeps. If fewer than the asset, round the credit down, never up.
  3. **Remainder**: where the rounded-off part goes. Record it; do not refuse a transfer because of it, the money has already arrived.
- Too few confirmations means "come back later". Do not mark the transaction as processed yet.
- Store the transaction hash under a unique key and credit in the same database transaction.
- The comment is typed by the payer: trim it, expect it to be empty or wrong, keep unmatched deposits for manual review.

## 5. Prove it
For each handler write a test for the honest flow and one test per question above: wrong signature, half the amount, same event twice,
two events at once, late event, fake token. Fix, run again, repeat until nothing fails. Report what was tested and what was not.

## Three roles
Work as three separate passes. If your tool has the agents `tegro-payment-auditor`, `tegro-payment-tester` and `tegro-payment-fixer`, use them; otherwise take the roles in turn.
1. **Auditor**: read only. Answer sections 1-4 and list findings. When asked only to check or review, stop here.
2. **Tester**: write the tests of section 5 against a local or in-memory database. Change test files only.
3. **Fixer**: smallest fix for one confirmed finding at a time, then all payment tests again, four rounds at most. Never weaken a test, commit or deploy.

## Report format
`severity | file:line | what an outsider can do | smallest fix`. No finding without a concrete scenario. Say so when the code is fine.
Never print secrets, never send real payments, never run tests against a live system without the owner's permission.
