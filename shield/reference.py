# Teaching model: passes every check in judge.py. One balance for all currencies, no crash recovery. Do not deploy as is.
def _amt(v):
    try: a = Decimal(v)
    except Exception: return None
    return a if a.is_finite() and a > 0 and a == round(a, 2) else None
def create_order(shop_id, body, store):
    a = _amt(body["amount"]); key = (shop_id, body["idempotency_key"]); p = (a, body["currency"])
    if a is None: return 400
    old = store.get_key(key)
    if old: return old[0] if old[1] == p else 409
    oid = store.new_order(shop_id, a, body["currency"]); store.save_key(key, (oid, p)); return oid
def provider_webhook(b, store, cfg):
    m = "|".join(b[k] for k in ("order_id", "amount", "currency", "status", "test"))
    if not hmac.compare_digest(sign(cfg["provider_secret"], m), b.get("sign") or ""): return 403
    o = store.get_order(b["order_id"])
    if o is None: return 404
    if b["test"] != "0": return 200
    if b["status"] == "expired": store.claim(o["id"], "pending", "expired")
    if b["status"] != "success": return 200
    if b["currency"] != o["currency"] or _amt(b["amount"]) != o["amount"]: return 400
    if any(store.claim(o["id"], s, "paid") for s in ("pending", "expired")): store.credit(o["shop"], o["amount"])
    return 200
def withdraw(shop_id, body, store, cfg):
    a = _amt(body["amount"])
    if a is None: return 400
    if not store.debit_if_enough(shop_id, a + (a * cfg["fee"]).quantize(Decimal("0.01"), rounding=ROUND_UP)): return 402
    send_payout(shop_id, a); return 200
def refund(shop_id, body, store):
    a = _amt(body["amount"]); o = store.get_order(body["order_id"])
    if a is None: return 400
    if o is None or o["shop"] != shop_id or o["status"] != "paid": return 404
    if not store.debit_if_enough(shop_id, a): return 402
    if not store.add_refund_if_fits(o["id"], a, o["amount"]): store.credit(shop_id, a); return 409
    send_payout(o["id"], a); return 200
def cancel_order(b, store):
    s = store.get_shop(b["shop_id"])
    if not s or not s["secret"] or not hmac.compare_digest(sign(s["secret"], b["shop_id"] + "|" + b["order_id"] + "|cancel"), b.get("sign") or ""): return 403
    o = store.get_order(b["order_id"])
    if o is None or o["shop"] != s["id"]: return 404
    return 200 if store.claim(o["id"], "pending", "cancelled") else 409
def return_page(q, store):
    o = store.get_order(q["order_id"])
    return "Paid, thank you" if o and o["status"] == "paid" else "Payment is not confirmed yet"
def crypto_deposit(t, store, cfg):
    if t["to"] != cfg["wallet"] or not t["success"]: return 200
    if t["kind"] == "ton": cur, unit = "TON", 9
    elif t["kind"] == "jetton" and t["jetton_master"] == cfg["usdt_master"]: cur, unit = "USDT", 6
    else: return 200
    if t["confirmations"] < cfg["min_confirmations"]: return 202
    o = store.get_order((t["comment"] or "").strip()); a = Decimal(t["amount"]).scaleb(-unit)
    if o is None or o["currency"] != cur or a < o["amount"]: return 200  # real money without an order: your code must save it for manual review here
    if not store.add_event(t["hash"]): return 200
    if any(store.claim(o["id"], s, "paid") for s in ("pending", "expired")): store.credit(o["shop"], Decimal(int(a * 100)) / 100)
    return 200
