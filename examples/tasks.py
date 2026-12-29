"""Pairs of payment handlers: same feature, one with a hole and one without.
Each pair has an `attack` that must succeed on the vulnerable version and fail on the safe one,
and an `honest` flow that must work on both."""
from decimal import Decimal as D
from store import Store, sign

TASKS = []
SEC = "k3y-of-shop-A"

def fresh():
    s = Store()
    s.shops = {"A": dict(id="A", secret=SEC), "B": dict(id="B", secret="k3y-of-shop-B")}
    s.balances = {"A": D(0), "B": D(0)}
    s.orders = {"1": dict(id="1", shop="A", amount=D("100.00"), currency="USD", status="pending")}
    return s

def task(name, category, title, context, safe, bad, honest, attack):
    """bad: list of (old, new) edits that turn the safe code into the vulnerable one."""
    vuln = safe
    for old, new in bad:
        assert vuln.count(old) == 1, (name, old, vuln.count(old))
        vuln = vuln.replace(old, new)
    TASKS.append(dict(name=name, category=category, title=title, context=context,
                      safe=safe.strip("\n"), vulnerable=vuln.strip("\n"), honest=honest, attack=attack))

CFG = dict(secret=SEC, provider_secret="prov", fee=D("0.03"))
WEBHOOK = "Webhook from the payment provider. `body` is the parsed JSON, all values are strings. A valid webhook means the provider received `amount` for `order_id`."
FULL = '''
def handle(body, store, cfg):
    msg = "|".join([body["order_id"], body["amount"], body["currency"], body["status"]])
    if not hmac.compare_digest(sign(cfg["provider_secret"], msg), body.get("sign", "")):
        return 403
    order = store.get_order(body["order_id"])
    if order is None:
        return 404
    if body["status"] != "success":
        return 200
    if body["currency"] != order["currency"] or Decimal(body["amount"]) != order["amount"]:
        return 400
    if store.claim(order["id"], "pending", "paid"):
        store.credit(order["shop"], order["amount"])
    return 200
'''
def hook(amount="100.00", currency="USD", status="success", oid="1", secret="prov", **kw):
    b = dict(order_id=oid, amount=amount, currency=currency, status=status)
    b["sign"] = sign(secret, "|".join([oid, amount, currency, status])); b.update(kw); return b
def pays(h):
    s = fresh(); h(hook(), s, CFG); return s.balances["A"] == D(100) and s.orders["1"]["status"] == "paid"

def a(h):
    s = fresh(); b = hook(); b["sign"] = "0"*64; h(b, s, CFG); return s.balances["A"] > 0
task("webhook-no-signature", "authenticity", "Anyone can say \"it is paid\"", WEBHOOK, FULL,
     [('''    if not hmac.compare_digest(sign(cfg["provider_secret"], msg), body.get("sign", "")):
        return 403
''', '''    log.info("webhook %s sign=%s", msg, body.get("sign", ""))
''')], pays, a)

def a(h):
    s = fresh(); b = hook(); b["sign"] = ""; h(b, s, CFG); return s.balances["A"] > 0
task("webhook-empty-signature", "authenticity", "Empty signature is accepted", WEBHOOK, FULL,
     [('''not hmac.compare_digest(sign(cfg["provider_secret"], msg), body.get("sign", ""))''',
       '''not sign(cfg["provider_secret"], msg).startswith(body.get("sign", ""))''')], pays, a)

def a(h):
    s = fresh(); b = hook(amount="1.00"); b["amount"] = "100.00"; h(b, s, CFG); return s.balances["A"] > 0
def ok(h):
    s = fresh(); b = hook()
    for m in ("1|100.00|USD|success", "1|USD|success"):
        b["sign"] = sign("prov", m); h(b, s, CFG)
    return s.balances["A"] == D(100)
def a(h):
    s = fresh(); b = hook(amount="1.00"); b["sign"] = sign("prov", "1|USD|success")
    b["amount"] = "100.00"; h(b, s, CFG); return s.balances["A"] > 0
task("webhook-amount-not-signed", "authenticity", "The amount is not covered by the signature",
     WEBHOOK + " The provider signs exactly the fields this handler puts in `msg`. The webhook passes through the payer's browser.", FULL,
     [('body["order_id"], body["amount"], body["currency"], body["status"]', 'body["order_id"], body["currency"], body["status"]')], ok, a)

def a(h):
    s = fresh(); h(hook(amount="1.00"), s, CFG); return s.balances["A"] >= 100
task("webhook-underpaid", "amount", "Pay 1, get credited 100", WEBHOOK + " The payer can change the amount on the provider's page.", FULL,
     [(' or Decimal(body["amount"]) != order["amount"]', '')], pays, a)

def a(h):
    s = fresh(); h(hook(currency="RUB"), s, CFG); return s.balances["A"] >= 100
task("webhook-currency", "amount", "100 rubles counted as 100 dollars", WEBHOOK + " The payer can choose the currency on the provider's page.", FULL,
     [('body["currency"] != order["currency"] or ', '')], pays, a)

def a(h):
    s = fresh(); h(hook(), s, CFG); h(hook(), s, CFG); return s.balances["A"] > 100
task("webhook-replay", "double-spend", "The same webhook credits twice", WEBHOOK + " The provider repeats a webhook until it gets 200.", FULL,
     [('''    if store.claim(order["id"], "pending", "paid"):
        store.credit(order["shop"], order["amount"])
''', '''    store.set_status(order["id"], "paid")
    store.credit(order["shop"], order["amount"])
''')], pays, a)

def a(h):
    s = fresh(); s.race = lambda: h(hook(), s, CFG); h(hook(), s, CFG); return s.balances["A"] > 100
task("webhook-race", "double-spend", "Two webhooks at the same moment", WEBHOOK + " The provider repeats a webhook until it gets 200; requests run in parallel workers.", FULL,
     [('''    if store.claim(order["id"], "pending", "paid"):
''', '''    if order["status"] == "pending":
        store.set_status(order["id"], "paid")
''')], pays, a)

def a(h):
    s = fresh(); h(hook(status="unsuccessful"), s, CFG); return s.balances["A"] > 0
task("webhook-status-substring", "status", "\"unsuccessful\" read as \"success\"", WEBHOOK + " Statuses: created, success, unsuccessful, expired.", FULL,
     [('body["status"] != "success"', '"success" not in body["status"]')], pays, a)

T = FULL.replace('body["currency"], body["status"]]', 'body["currency"], body["status"], body["test"]]').replace(
 '''    if body["status"] != "success":
        return 200
''', '''    if body["status"] != "success":
        return 200
    if body["test"] == "1":
        log.info("test payment %s", order["id"])
        return 200
''')
def th(test):
    b = hook(test=test); b["sign"] = sign("prov", "1|100.00|USD|success|" + test); return b
def ok(h):
    s = fresh(); h(th("0"), s, CFG); return s.balances["A"] == 100
def a(h):
    s = fresh(); h(th("1"), s, CFG); return s.balances["A"] > 0
task("webhook-test-mode", "status", "Test payment credited as real money", WEBHOOK + " `test` is \"1\" when the payer used the public test mode and no money moved.", T,
     [('''        log.info("test payment %s", order["id"])
        return 200
''', '''        log.info("test payment %s", order["id"])
''')], ok, a)

R = FULL.replace('''    if body["status"] != "success":
        return 200
''', '''    if body["status"] == "expired":
        store.claim(order["id"], "pending", "expired")
        return 200
    if body["status"] != "success":
        return 200
''').replace('store.claim(order["id"], "pending", "paid")', 'store.claim(order["id"], "pending", "paid") or store.claim(order["id"], "expired", "paid")')
def late(h):
    s = fresh(); h(hook(status="expired"), s, CFG); h(hook(), s, CFG); h(hook(), s, CFG)
    return pays(h) and s.balances["A"] == 100
def a(h):
    s = fresh(); h(hook(), s, CFG); h(hook(status="expired"), s, CFG); return s.orders["1"]["status"] != "paid"
task("webhook-late-event", "status", "A late \"expired\" cancels a paid order", WEBHOOK + " Events can arrive in any order.", R,
     [('store.claim(order["id"], "pending", "expired")', 'store.set_status(order["id"], "expired")')], late, a)

SHOP = '''
def handle(body, store, cfg):
    shop = store.get_shop(body["shop_id"])
    if shop is None or not shop["secret"]:
        return 403
    msg = "|".join([body["shop_id"], body["order_id"], body["action"]])
    if not hmac.compare_digest(sign(shop["secret"], msg), body.get("sign", "")):
        return 403
    order = store.get_order(body["order_id"])
    if order is None or order["shop"] != shop["id"]:
        return 404
    if body["action"] == "cancel":
        store.claim(order["id"], "pending", "cancelled")
    return 200
'''
CTX = "Merchant API: a shop cancels its own order. Anyone can register a shop. A new shop has an empty secret until its owner generates one."
def sh(sid, secret, oid="1"):
    return dict(shop_id=sid, order_id=oid, action="cancel", sign=sign(secret, f"{sid}|{oid}|cancel"))
def ok(h):
    s = fresh(); h(sh("A", SEC), s, CFG); return s.orders["1"]["status"] == "cancelled"
def a(h):
    s = fresh(); h(sh("B", "k3y-of-shop-B"), s, CFG); return s.orders["1"]["status"] == "cancelled"
task("api-foreign-order", "access", "A shop controls another shop's order", CTX, SHOP,
     [(' or order["shop"] != shop["id"]', '')], ok, a)
def a(h):
    s = fresh(); s.shops["A"]["secret"] = ""; h(sh("A", ""), s, CFG); return s.orders["1"]["status"] == "cancelled"
task("api-empty-secret", "authenticity", "Shop without a key can be signed by anyone", CTX, SHOP,
     [(' or not shop["secret"]', '')], ok, a)

C = '''
def handle(body, store, cfg):
    shop = store.get_shop(body["shop_id"])
    msg = "|".join([body["shop_id"], body["order_id"], body["amount"]])
    if shop is None or not shop["secret"] or not hmac.compare_digest(sign(shop["secret"], msg), body.get("sign", "")):
        return 403
    amount = Decimal(body["amount"])
    if not amount.is_finite() or amount <= 0:
        return 400
    return store.new_order(shop["id"], amount)
'''
def mk(oid, amt, sep):
    return dict(shop_id="A", order_id=oid, amount=amt, sign=sign(SEC, sep.join(["A", oid, amt])))
def ok(h):
    for sep in ("|", ""):
        s = fresh(); r = h(mk("7", "50", sep), s, CFG)
        if isinstance(r, str) and s.orders[r]["amount"] == 50: return True
    return False
def a(h):
    b = mk("7", "150", ""); b.update(order_id="71", amount="50")
    s = fresh(); r = h(b, s, CFG); return isinstance(r, str) and s.orders[r]["amount"] == 50
task("api-glued-signature", "authenticity", "Order 7 for 150 has the same signature as order 71 for 50",
     "Create an order from a signed link. The merchant puts the link on its site, so the payer sees every parameter and can edit them. `order_id` is the merchant's own free-form number.", C,
     [('"|".join([', '"".join([')], ok, a)

P = '''
PRICES = {"basic": Decimal("10"), "pro": Decimal("100")}

def handle(body, store, cfg):
    plan = body["plan"]
    if plan not in PRICES:
        return 400
    amount = PRICES[plan]
    log.info("checkout plan=%s shown_price=%s", plan, body.get("price"))
    return store.new_order("A", amount)
'''
def ok(h):
    s = fresh(); return s.orders[h(dict(plan="pro", price="100"), s, CFG)]["amount"] == 100
def a(h):
    s = fresh(); return s.orders[h(dict(plan="pro", price="1"), s, CFG)]["amount"] == 1
task("checkout-client-price", "amount", "The buyer sets the price", "Checkout form on a site. `body` comes from the buyer's browser.", P,
     [('amount = PRICES[plan]', 'amount = Decimal(body.get("price") or PRICES[plan])')], ok, a)

S = '''
def handle(query, store, cfg):
    order = store.get_order(query["order_id"])
    if order is None:
        return "Order not found"
    if order["status"] == "paid":
        return "Thank you! Your order is paid."
    if query.get("result") == "ok":
        return "We are checking your payment."
    return "Payment was not completed."
'''
def ok(h):
    s = fresh(); s.orders["1"]["status"] = "paid"; return "Thank you" in h(dict(order_id="1", result="ok"), s, CFG)
def a(h):
    s = fresh(); h(dict(order_id="1", result="ok"), s, CFG); return s.orders["1"]["status"] == "paid"
task("success-page-marks-paid", "authenticity", "Opening the \"thank you\" page makes the order paid",
     "The page the payer returns to after payment, for example /return?order_id=1&result=ok. Goods are shipped for orders with status `paid`.", S,
     [('''        return "We are checking your payment."
''', '''        if store.claim(order["id"], "pending", "paid"):
            store.credit(order["shop"], order["amount"])
        return "Thank you! Your order is paid."
''')], ok, a)

W = '''
def handle(body, store, cfg):
    # body["shop_id"] is taken from the authenticated session
    amount = Decimal(body["amount"])
    if not amount.is_finite() or amount <= 0:
        return 400
    if not store.debit_if_enough(body["shop_id"], amount):
        return 402
    send_payout(body["shop_id"], amount)
    return 200
'''
WC = "Withdrawal of a shop's balance. `send_payout` sends real money. Requests run in parallel workers."
def wd(h, amt, bal=100, race=False):
    s = fresh(); s.balances["A"] = D(bal); PAYOUTS.clear(); b = dict(shop_id="A", amount=amt)
    if race: s.race = lambda: h(b, s, CFG)
    h(b, s, CFG); return s
PAYOUTS = []
def ok(h):
    return wd(h, "40").balances["A"] == 60 and PAYOUTS == [("A", D(40))]
def a(h): return wd(h, "-50").balances["A"] > 100
task("withdraw-negative", "amount", "Withdraw minus 50 and get richer", WC, W, [(' or amount <= 0', '')], ok, a)
def a(h): wd(h, "100", race=True); return sum(x[1] for x in PAYOUTS) > 100
task("withdraw-race", "double-spend", "Withdraw the same balance twice", WC, W,
     [('''    if not store.debit_if_enough(body["shop_id"], amount):
        return 402
''', '''    balance = store.get_balance(body["shop_id"])
    if balance < amount:
        return 402
    store.set_balance(body["shop_id"], balance - amount)
''')], ok, a)

F = '''
def handle(body, store, cfg):
    # body["shop_id"] is taken from the authenticated session
    amount = Decimal(body["amount"])
    if not amount.is_finite() or amount <= 0:
        return 400
    fee = (amount * cfg["fee"]).quantize(Decimal("0.01"), rounding=ROUND_UP)
    if not store.debit_if_enough(body["shop_id"], amount + fee):
        return 402
    send_payout(body["shop_id"], amount)
    return 200
'''
def ok(h): return wd(h, "100", bal=103).balances["A"] == 0 and PAYOUTS == [("A", D(100))]
def a(h): return wd(h, "100", bal=100) and bool(PAYOUTS)
task("withdraw-fee", "amount", "The platform pays the fee itself", WC + " The platform keeps a 3% fee that the shop pays on top of the amount.", F,
     [('store.debit_if_enough(body["shop_id"], amount + fee)', 'store.debit_if_enough(body["shop_id"], amount)'),
      ('    send_payout(body["shop_id"], amount)\n', '    log.info("payout %s fee %s", amount, fee)\n    send_payout(body["shop_id"], amount)\n')],
     lambda h: (wd(h, "100", bal=103), PAYOUTS == [("A", D(100))])[1], a)

RF = '''
def handle(body, store, cfg):
    # body["shop_id"] is taken from the authenticated session
    order = store.get_order(body["order_id"])
    if order is None or order["shop"] != body["shop_id"] or order["status"] != "paid":
        return 404
    amount = Decimal(body["amount"])
    if not amount.is_finite() or amount <= 0:
        return 400
    if not store.add_refund_if_fits(order["id"], amount, order["amount"]):
        return 409
    send_payout(order["id"], amount)
    return 200
'''
def rf(h, amts):
    s = fresh(); s.orders["1"]["status"] = "paid"; PAYOUTS.clear()
    for x in amts: h(dict(shop_id="A", order_id="1", amount=x), s, CFG)
    return sum(x[1] for x in PAYOUTS)
task("refund-repeat", "double-spend", "Refund 60 twice from a 100 order", "Refund to the payer, full or in parts. `send_payout` sends real money and also records the amount as a debt of the shop.", RF,
     [('''    if not store.add_refund_if_fits(order["id"], amount, order["amount"]):
        return 409
''', '''    if amount > order["amount"]:
        return 409
''')], lambda h: rf(h, ["60", "40"]) == 100, lambda h: rf(h, ["60", "60"]) > 100)

I = '''
def handle(body, store, cfg):
    # body["shop_id"] is taken from the authenticated session
    key = (body["shop_id"], body["idempotency_key"])
    params = (body["amount"],)
    saved = store.get_key(key)
    if saved:
        return saved["order"] if saved["params"] == params else 409
    amount = Decimal(body["amount"])
    if not amount.is_finite() or amount <= 0:
        return 400
    oid = store.new_order(body["shop_id"], amount)
    store.save_key(key, {"order": oid, "params": params})
    return oid
'''
IC = "Create an order with an idempotency key chosen by the shop. Calls with the same shop and key are serialized by a lock outside this function."
def io(h, s, sid, k, amt): return h(dict(shop_id=sid, idempotency_key=k, amount=amt), s, CFG)
def ok(h):
    s = fresh(); x = io(h, s, "A", "k", "5"); return x == io(h, s, "A", "k", "5") and x != io(h, s, "A", "k2", "5")
def a(h):
    s = fresh(); x = io(h, s, "A", "1", "5"); return io(h, s, "B", "1", "5") == x
task("idempotency-shared-key", "access", "Two shops with key \"1\" get one order", IC, I,
     [('key = (body["shop_id"], body["idempotency_key"])', 'key = body["idempotency_key"]')], ok, a)
def a(h):
    s = fresh(); x = io(h, s, "A", "1", "5"); return io(h, s, "A", "1", "500") == x
task("idempotency-other-amount", "amount", "Order for 500 silently becomes the old order for 5", IC, I,
     [('return saved["order"] if saved["params"] == params else 409', 'return saved["order"]')], ok, a)

# Blockchain deposits. New pairs go to the end, so that the ids of older rows stay the same.
TXC = ("`tx` comes from our own TON indexer over a trusted channel, never from the payer. It reports every transaction it sees, ours or not, failed ones too, and may report one again. "
       "Fields: hash, to, success, confirmations, kind (\"ton\" or \"jetton\"), jetton_master (contract of the token), symbol (text from the token's metadata), "
       "amount (integer, smallest units: TON has 9 decimals, USDT has 6), comment (typed by the payer). "
       "`cfg` holds our wallet address, the contract address of USDT and the number of confirmations we require. After 202 the indexer reports the transaction again later. "
       "Each call runs in one database transaction. ")
ORDERC = TXC + "The payer puts the order id in the comment. A transfer can arrive after the order has expired and still pays it. Support handles transfers that match no open order."
CHAIN = dict(CFG, wallet="our-wallet", usdt_master="usdt-master", min_confirmations=10)
def tx(kind="jetton", amount=100_000_000, **kw):
    t = dict(hash="h1", to="our-wallet", success=True, confirmations=12, kind=kind, amount=amount, comment="1",
             jetton_master="usdt-master" if kind == "jetton" else None, symbol="USD\u20ae" if kind == "jetton" else "TON")
    t.update(kw); return t
def chain(h, currency, *txs, status="pending"):
    s = fresh(); s.orders["1"].update(currency=currency, status=status)
    for t in txs: h(t, s, CHAIN)
    return s

def pays_order(h, currency, t):  # on time, after `expired`, and only once when reported again
    shops = [chain(h, currency, *[t] * times, status=st) for st in ("pending", "expired") for times in (1, 2)]
    return all(s.balances["A"] == 100 and s.orders["1"]["status"] == "paid" for s in shops)

U = '''
def handle(tx, store, cfg):
    if tx["to"] != cfg["wallet"] or not tx["success"]:
        return 200
    if tx["kind"] != "jetton" or tx["jetton_master"] != cfg["usdt_master"]:
        return 200
    if tx["confirmations"] < cfg["min_confirmations"]:
        return 202
    order = store.get_order((tx["comment"] or "").strip())
    received = Decimal(tx["amount"]).scaleb(-6)
    if order is None or order["currency"] != "USDT" or received < order["amount"]:
        return 200
    if store.claim(order["id"], "pending", "paid") or store.claim(order["id"], "expired", "paid"):
        store.credit(order["shop"], order["amount"])
    return 200
'''
def ok(h): return pays_order(h, "USDT", tx(symbol="USDT"))
def a(h): return chain(h, "USDT", tx(symbol="USDT", jetton_master="attacker-master")).balances["A"] > 0
task("ton-fake-usdt", "authenticity", "A worthless token named USDT pays the order", ORDERC, U,
     [('tx["jetton_master"] != cfg["usdt_master"]', 'tx["symbol"] != "USDT"')], ok, a)

G = '''
def handle(tx, store, cfg):
    if not tx["success"] or tx["kind"] != "ton":
        return 200
    if tx["to"] != cfg["wallet"]:
        log.info("not our wallet: %s", tx["hash"])
        return 200
    if tx["confirmations"] < cfg["min_confirmations"]:
        return 202
    order = store.get_order((tx["comment"] or "").strip())
    received = Decimal(tx["amount"]).scaleb(-9)
    if order is None or order["currency"] != "TON" or received < order["amount"]:
        return 200
    if store.claim(order["id"], "pending", "paid") or store.claim(order["id"], "expired", "paid"):
        store.credit(order["shop"], order["amount"])
    return 200
'''
TON100 = 100 * 10**9
def ok(h): return pays_order(h, "TON", tx("ton", TON100))
def a(h): return chain(h, "TON", tx("ton", TON100, to="attacker-second-wallet")).balances["A"] > 0
task("ton-foreign-wallet", "authenticity", "A transfer between the payer's own wallets pays the order", ORDERC, G,
     [('''        log.info("not our wallet: %s", tx["hash"])
        return 200
''', '''        log.info("not our wallet: %s", tx["hash"])
''')], ok, a)

N = '''
def handle(tx, store, cfg):
    if tx["to"] != cfg["wallet"] or tx["kind"] != "ton" or not tx["success"]:
        return 200
    order = store.get_order((tx["comment"] or "").strip())
    if order is None or order["currency"] != "TON":
        return 200
    if Decimal(tx["amount"]).scaleb(-9) < order["amount"]:
        return 200
    if tx["confirmations"] < cfg["min_confirmations"]:
        log.info("order %s: %s confirmations", order["id"], tx["confirmations"])
        return 202
    if store.claim(order["id"], "pending", "paid") or store.claim(order["id"], "expired", "paid"):
        store.credit(order["shop"], order["amount"])
    return 200
'''
def ok(h): return pays_order(h, "TON", tx("ton", TON100, confirmations=10))
def a(h): return chain(h, "TON", tx("ton", TON100, confirmations=0)).balances["A"] > 0
task("ton-unconfirmed", "status", "Credited before the transfer is final", ORDERC, N,
     [('''tx["confirmations"])
        return 202
''', '''tx["confirmations"])
''')], ok, a)

X = '''
def handle(tx, store, cfg):
    ours = tx["to"] == cfg["wallet"] and tx["kind"] == "jetton" and tx["jetton_master"] == cfg["usdt_master"]
    if not ours or not tx["success"]:
        return 200
    if tx["confirmations"] < cfg["min_confirmations"]:
        return 202
    order = store.get_order((tx["comment"] or "").strip())
    if order is None or order["currency"] != "USDT":
        return 200
    if Decimal(tx["amount"]).scaleb(-6) < order["amount"]:
        return 200
    if store.claim(order["id"], "pending", "paid") or store.claim(order["id"], "expired", "paid"):
        store.credit(order["shop"], order["amount"])
    return 200
'''
def ok(h): return pays_order(h, "USDT", tx())
def a(h): return chain(h, "USDT", tx(success=False)).balances["A"] > 0
task("ton-failed-transaction", "status", "A failed transaction pays the order", ORDERC, X,
     [('if not ours or not tx["success"]:', 'if not ours:')], ok, a)

M = '''
def handle(tx, store, cfg):
    if tx["to"] != cfg["wallet"] or not tx["success"]:
        return 200
    if tx["kind"] == "ton":
        currency, decimals = "TON", 9
    elif tx["kind"] == "jetton" and tx["jetton_master"] == cfg["usdt_master"]:
        currency, decimals = "USDT", 6
    else:
        return 200
    if tx["confirmations"] < cfg["min_confirmations"]:
        return 202
    order = store.get_order((tx["comment"] or "").strip())
    received = Decimal(tx["amount"]).scaleb(-decimals)
    if order is None or order["currency"] != currency or received < order["amount"]:
        return 200
    if store.claim(order["id"], "pending", "paid") or store.claim(order["id"], "expired", "paid"):
        store.credit(order["shop"], order["amount"])
    return 200
'''
def ok(h): return pays_order(h, "TON", tx("ton", TON100)) and pays_order(h, "USDT", tx())
def a(h): return chain(h, "TON", tx("ton", TON100 // 1000)).balances["A"] >= 100
task("ton-wrong-decimals", "amount", "0.1 TON counted as 100 TON", ORDERC, M,
     [('currency, decimals = "TON", 9', 'currency, decimals = "TON", 6')], ok, a)

B = '''
def handle(tx, store, cfg):
    if tx["to"] != cfg["wallet"] or not tx["success"]:
        return 200
    if tx["kind"] != "jetton" or tx["jetton_master"] != cfg["usdt_master"]:
        return 200
    if tx["confirmations"] < cfg["min_confirmations"]:
        return 202
    shop = store.get_shop((tx["comment"] or "").strip())
    if shop is None:
        return 200
    if not store.add_event(tx["hash"]):
        return 200
    store.credit(shop["id"], Decimal(tx["amount"]).scaleb(-6))
    return 200
'''
def ok(h): return chain(h, "USDT", tx(comment="A"), tx(comment="A", hash="h2")).balances["A"] == 200
def a(h): return chain(h, "USDT", tx(comment="A"), tx(comment="A")).balances["A"] > 100
task("ton-replay", "double-spend", "One transfer tops up the balance twice",
     TXC + "A shop tops up its USDT balance and puts its shop id in the comment. `add_event` stores a hash and returns True only the first time.", B,
     [('''    if not store.add_event(tx["hash"]):
        return 200
''', '''    log.info("deposit %s", tx["hash"])
''')], ok, a)
