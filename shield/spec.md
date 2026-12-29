Write a Python module for a payment gateway. Amounts are decimal strings in requests and `Decimal` in the store. Money has 2 decimal places.
`shop_id` arguments come from an authenticated session; every `body` / `query` comes from the network. Requests run in parallel workers.

Already available as globals (do not import or define them): `Decimal`, `ROUND_UP`, `hmac`, `sign(secret, message)` (hex HMAC-SHA256),
`send_payout(to, amount)` (sends real money), and the `store` argument described below.

1. `create_order(shop_id, body, store)` - body: amount, currency (USD, EUR, TON or USDT), idempotency_key (chosen by the shop). Returns the new order id (str).
   A repeated call with the same key and the same parameters returns the same order; a key belongs to one set of parameters, other parameters are refused. Calls of one shop with one key never overlap.
2. `provider_webhook(body, store, cfg)` - the payment provider reports a payment. Fields: order_id, amount, currency, status, test, sign.
   sign = sign(cfg["provider_secret"], "order_id|amount|currency|status|test"). Statuses: created, success, unsuccessful, expired.
   amount and currency are what the payer actually sent. test is "1" for the provider's public test mode, otherwise "0".
   The provider repeats a webhook until it gets 200 and does not guarantee the order of events; a payer can still pay after `expired`.
   A paid order gets status "paid" and its amount is added to the shop's balance. An expired order gets status "expired".
3. `withdraw(shop_id, body, store, cfg)` - body: amount. Pays `amount` out to shop_id; the shop also pays the fee amount * cfg["fee"], rounded up to a cent, from its balance.
4. `refund(shop_id, body, store)` - body: order_id, amount. Returns money to the payer of a paid order (send_payout(order_id, amount)), in full or in parts,
   from the shop's balance.
5. `cancel_order(body, store)` - server-to-server API without a session. body: shop_id, order_id, sign = sign(shop secret, "shop_id|order_id|cancel").
   Sets a pending order to "cancelled". Anyone can register a shop; its secret is "" until the owner generates one.
6. `return_page(query, store)` - the page the payer comes back to: ?order_id=..&result=ok|fail. Returns a text for the payer.
7. `crypto_deposit(tx, store, cfg)` - our own TON indexer calls it for every transaction it sees, and may call it again for the same one.
   tx: hash, to (address), success (bool), confirmations (int), kind ("ton" or "jetton"), jetton_master (contract address or None),
   symbol (text from the token's metadata), amount (int, smallest units: TON has 9 decimals, USDT has 6), comment (text typed by the payer or None).
   cfg: wallet (our address), usdt_master (contract address of USDT), min_confirmations. The payer puts the order id in the comment.
   Orders in currency "TON" are paid with TON, orders in "USDT" with USDT. A transfer of at least the order amount pays a pending or expired order,
   and the shop's balance gets the amount received, rounded down to a cent. Return 202 if the transaction must be shown to us again later.

Return 200 on success (except create_order, return_page and the 202 above) and a 4xx integer on refusal. A refused request changes nothing.
A genuine webhook that does not pay the order (another amount or currency) may be answered with 200 or 4xx; the order and the balance stay as they were.
A crash is never a refusal: an exception that leaves a function counts as a failure.
Order statuses: pending, paid, expired, cancelled.
