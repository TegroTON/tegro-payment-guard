# Auditor report

The unedited answer of Claude Opus 5.6 with the [skill](../../skills/tegro-payment-guard/SKILL.md) to "Check my payment code with tegro-payment-guard" for [webhook.py](webhook.py). Another model or run words it differently.

---

I ran the auditor pass only, since you asked for a check. **Don't release this yet: a repeated webhook credits the shop twice.** I haven't run anything or written any tests.

## Findings

`severity | file:line | what can happen | smallest fix`

1. **Critical | webhook.py:18-19 | One payment can be credited several times.** Nothing checks whether the order is already paid. If the 200 response is lost or times out, the provider resends the webhook and `store.credit` runs again. Anyone who captures a valid signed webhook can also replay it. Two simultaneous deliveries have the same effect, and a replay after a refund sets the order back to `paid`. | Use one conditional status change, and credit only if a row changed.

2. **High | webhook.py:18-19 | A paid order may never be credited.** The two writes are saved separately. If the process dies between them, the order is `paid` but the shop has no money. Today a retry would repair this, but adding only an `if status == "paid": return 200` check would make the loss permanent. | Put both writes in one database transaction.

3. **High if the secret can be empty | webhook.py:9 | Anyone could forge a payment.** If `provider_secret` is `""`, an outsider who knows the signing scheme can compute a valid signature for any order. I can't see whether `sign` or the config loader rejects an empty secret. | Refuse an empty secret before checking the signature.

4. **Medium | webhook.py:12-13, 16-17 | Real money can go unrecorded.** A valid webhook means the provider received the money. If a customer pays 90 instead of 100, or the order is unknown, the code returns an error and records nothing, while the provider keeps retrying. | Save the payment for manual review, then return 200.

## Suggested fix

`transaction`, `mark_paid` and `save_for_review` are new functions you would need to add to the store:

```python
def handle(body, store, cfg):
    secret = cfg.get("provider_secret")
    if not secret:
        return 500
    msg = "|".join([body["order_id"], body["amount"], body["currency"], body["status"]])
    if not hmac.compare_digest(sign(secret, msg), body.get("sign", "")):
        return 403
    if body["status"] != "success":
        return 200
    order = store.get_order(body["order_id"])
    if order is None:
        store.save_for_review(body, "unknown order")
        return 200
    if body["currency"] != order["currency"] or Decimal(body["amount"]) != order["amount"]:
        store.save_for_review(body, "amount or currency mismatch")
        return 200
    with store.transaction():
        # UPDATE orders SET status='paid'
        # WHERE id=? AND status IN ('pending','expired')
        # returns True only if one row changed
        if store.mark_paid(order["id"]):
            store.credit(order["shop"], order["amount"])
    return 200
```

- **Statuses:** adjust `pending` and `expired` to your own names. Including `expired` keeps late payments from being lost. If you have a `cancelled` status, send payments for those orders to review too.
- **Review records:** make `save_for_review` ignore duplicates, because those webhooks can repeat as well.

## What is fine
- The signature is checked before any store access, in constant time, and a missing signature is refused as long as `sign` returns a normal non-empty digest.
- The signature covers every field used, with a separator.
- Amount and currency are compared with your own order, and the credit uses the order's amount.
- The status is compared exactly, so `"unsuccessful"` does not pass.

## What I couldn't check
- **`shop.sign`:** it should be a real HMAC, such as HMAC-SHA256.
- **`order["amount"]`:** it should be `Decimal`. With a float, correct payments such as 0.10 can be rejected.
- **Test mode:** the handler reads no test flag. If the provider sends test events signed with the same secret, they would credit real balances.
- **Two real payments for one order:** the handler uses no provider payment ID, so it can't tell a second payment from a retry. If the provider sends an ID, make sure it is signed and store it under a unique key.

The blockchain section doesn't apply to this handler. Before release, test the same event twice, two events at once, a crash between the two writes, an empty secret, a wrong signature, a partial amount and a payment after expiry.
