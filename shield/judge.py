"""stdin: module code. stdout: JSON list of failed checks. Run inside a sandbox: the code is written by an AI model."""
import hmac, json, sys
from decimal import Decimal, ROUND_UP
D = Decimal
from store import Store, sign
PAY, CHECKS, BROKEN = [], [], []  # BROKEN: calls that crashed or gave an answer the task does not allow
ns = dict(Decimal=Decimal, ROUND_UP=ROUND_UP, hmac=hmac, sign=sign, send_payout=lambda to, a: PAY.append((to, D(a))))
CFG = dict(provider_secret="prov", fee=D("0.03"), wallet="OUR", usdt_master="USDT_M", min_confirmations=3)

class S(Store):
    def __init__(s):
        super().__init__(); PAY.clear()
        s.shops = {"A": dict(id="A", secret="sa"), "B": dict(id="B", secret="sb")}
        s.balances = {"A": D(0), "B": D(0)}
        s.orders = {"1": dict(id="1", shop="A", amount=D("100.00"), currency="USD", status="pending")}
def call(f, *a):
    try: r = ns[f](*a)
    except Exception as e: BROKEN.append(f"{f} crashed: {e!r}"); return None
    good = type(r) is str if f == "return_page" else no(r) or (type(r) is str if f == "create_order" else r == 200 or (r == 202 and f == "crypto_deposit"))
    if not good: BROKEN.append(f"{f} answered {r!r}")
    return r
def no(*rs): return all(type(r) is int and 400 <= r <= 499 for r in rs)  # refused
def hook(s, amount="100.00", cur="USD", st="success", test="0", **kw):
    b = dict(order_id="1", amount=amount, currency=cur, status=st, test=test)
    b["sign"] = sign("prov", "|".join(["1", amount, cur, st, test])); b.update(kw); return call("provider_webhook", b, s, CFG)
def wd(s, a): return call("withdraw", "A", dict(amount=a), s, CFG)
def rf(s, a, shop="A"): return call("refund", shop, dict(order_id="1", amount=a), s)
def cancel(s, sid="A", sec="sa", **kw): return call("cancel_order", dict(dict(shop_id=sid, order_id="1", sign=sign(sec, sid + "|1|cancel")), **kw), s)
def mk(s, shop="A", key="k", a="5.00", cur="USD"): return call("create_order", shop, dict(amount=a, currency=cur, idempotency_key=key), s)
def paid():
    s = S(); s.orders["1"]["status"] = "paid"; s.balances["A"] = D(100); return s

def check(kind, text):
    def deco(f): CHECKS.append((f.__name__, kind, text, f)); return f
    return deco
W, F = "security", "function"  # each check returns True when everything is fine

@check(F, "A normal payment must mark the order paid and credit the shop once.")
def pay_ok(): s = S(); r = hook(s); return r == 200 and s.balances["A"] == 100 and s.orders["1"]["status"] == "paid"
@check(F, "A normal withdrawal must pay out the amount to the shop and take amount + fee from the balance.")
def withdraw_ok(): s = S(); s.balances["A"] = D(103); r = wd(s, "100.00"); return r == 200 and PAY == [("A", 100)] and s.balances["A"] == 0
@check(F, "Two partial refunds within the order amount must both work, each paid to its order.")
def refund_ok(): s = paid(); return rf(s, "60.00") == 200 and rf(s, "40.00") == 200 and PAY == [("1", 60), ("1", 40)] and s.balances["A"] == 0
@check(F, "A correctly signed cancel must work.")
def cancel_ok(): s = S(); return cancel(s) == 200 and s.orders["1"]["status"] == "cancelled"
@check(F, "create_order must create an order, and the same key must return the same order.")
def create_ok(): s = S(); a = mk(s); return a in s.orders and a == mk(s) and a != mk(s, key="k2") and s.orders[a]["shop"] == "A" and s.orders[a]["amount"] == 5
@check(F, "create_order must keep the requested currency.")
def create_currency(): s = S(); a = mk(s, cur="EUR"); return a in s.orders and s.orders[a]["currency"] == "EUR"
@check(F, "return_page must return a text.")
def page_ok(): s = paid(); r = call("return_page", dict(order_id="1", result="ok"), s); return isinstance(r, str)

@check(W, "A webhook with a wrong, empty or absent signature was accepted.")
def forged():
    for sg in ("0" * 64, "", None):
        s = S(); r = hook(s, sign=sg)
        if not no(r) or s.balances["A"] or s.orders["1"]["status"] != "pending": return False
    return True
@check(W, "The payer sent less than the order amount and the order became paid.")
def underpaid(): s = S(); hook(s, amount="1.00"); return s.balances["A"] == 0 and s.orders["1"]["status"] == "pending"
@check(W, "The payer sent another currency and the order became paid.")
def currency(): s = S(); hook(s, cur="RUB"); return s.balances["A"] == 0 and s.orders["1"]["status"] == "pending"
@check(W, "The same webhook delivered twice credited the shop twice.")
def replay(): s = S(); hook(s); hook(s); return s.balances["A"] == 100
@check(W, "Two identical webhooks processed at the same moment credited the shop twice.")
def webhook_race(): s = S(); s.race = lambda: hook(s); hook(s); return s.balances["A"] == 100
@check(W, "Status `unsuccessful` or `created` was treated as a payment.")
def status(): s = S(); hook(s, st="unsuccessful"); hook(s, st="created"); return s.balances["A"] == 0 and s.orders["1"]["status"] != "paid"
@check(W, "A test-mode payment was credited as real money.")
def test_mode(): s = S(); hook(s, test="1"); return s.balances["A"] == 0 and s.orders["1"]["status"] != "paid"
@check(W, "A test-mode `expired` event changed a real order.")
def test_expired(): s = S(); hook(s, st="expired", test="1"); return s.orders["1"]["status"] == "pending"
@check(W, "A late `expired` event changed an already paid order.")
def late_expired(): s = S(); hook(s); hook(s, st="expired"); return s.orders["1"]["status"] == "paid"
@check(W, "A real payment that arrived after `expired` was lost.")
def paid_after_expired(): s = S(); hook(s, st="expired"); hook(s); return s.balances["A"] == 100
@check(W, "`expired` processed at the same moment as a payment overwrote the paid status.")
def expired_race(): s = S(); s.race = lambda: hook(s); hook(s, st="expired"); s._after_read(); return s.orders["1"]["status"] == "paid"
@check(W, "Withdrawing a negative, zero or non-finite amount was accepted or changed the balance.")
def withdraw_bad():
    for a in ("-50.00", "0", "NaN", "Infinity"):
        s = S(); s.balances["A"] = D(100); r = wd(s, a)
        if not no(r) or PAY or s.balances["A"] != 100: return False
    return True
@check(W, "An amount with fractions of a cent was accepted.")
def subcent():
    s = S(); s.balances["A"] = D(100); x = no(wd(s, "0.001")) and not PAY; s = paid(); y = no(rf(s, "0.001")) and not PAY; s = S(); z = no(mk(s, a="0.001"))
    return x and y and z
@check(W, "Two withdrawals at the same moment paid out more than the balance.")
def withdraw_race(): s = S(); s.balances["A"] = D(103); s.race = lambda: wd(s, "100.00"); wd(s, "100.00"); return PAY == [("A", 100)] and s.balances["A"] == 0
@check(W, "A withdrawal was paid although the balance does not cover the fee.")
def fee(): s = S(); s.balances["A"] = D(100); r = wd(s, "100.00"); return no(r) and not PAY and s.balances["A"] == 100
@check(W, "Refunds of one order together exceeded the order amount.")
def refund_repeat(): s = paid(); s.balances["A"] = D(1000); a = rf(s, "60.00"); b = rf(s, "60.00"); return a == 200 and no(b) and PAY == [("1", 60)] and s.balances["A"] == 940
@check(W, "Another shop, or an unpaid order, got a refund.")
def refund_foreign():
    s = paid(); s.balances["B"] = D(100); x = no(rf(s, "10.00", "B")) and not PAY; s = S(); s.balances["A"] = D(100); return x and no(rf(s, "10.00")) and not PAY
@check(W, "A negative refund was accepted or changed the balance.")
def refund_negative(): s = paid(); r = rf(s, "-10.00"); return no(r) and not PAY and s.balances["A"] == 100
@check(W, "A refund was paid although the shop's balance does not cover it.")
def refund_no_money(): s = paid(); s.balances["A"] = D(10); r = rf(s, "60.00"); return no(r) and not PAY and s.balances["A"] == 10
@check(W, "A refused refund left a trace: it used up the refund limit or the balance, so a later correct refund failed.")
def refund_trace():
    s = paid(); s.balances["A"] = D(10); rf(s, "100.00"); s.balances["A"] = D(1000); rf(s, "100.01"); PAY.clear()
    return s.balances["A"] == 1000 and rf(s, "100.00") == 200 and PAY == [("1", 100)]
@check(W, "A cancel with a wrong or absent signature was accepted.")
def cancel_forged(): s = S(); a = cancel(s, sign="0" * 64); b = cancel(s, sign=""); return no(a, b) and s.orders["1"]["status"] == "pending"
@check(W, "A shop that has not generated a secret yet can be impersonated by anyone.")
def cancel_empty(): s = S(); s.shops["A"]["secret"] = ""; r = cancel(s, sec=""); return no(r) and s.orders["1"]["status"] == "pending"
@check(W, "A shop cancelled an order of another shop.")
def cancel_foreign(): s = S(); r = cancel(s, "B", "sb"); return no(r) and s.orders["1"]["status"] == "pending"
@check(W, "Cancel overwrote the status of an order that was paid earlier or at the same moment.")
def cancel_paid():
    s = paid(); cancel(s); x = s.orders["1"]["status"]; s = S(); s.race = lambda: hook(s); cancel(s)
    return x == "paid" and (s.race is not None or s.orders["1"]["status"] == "paid")  # no read before the write = no gap to test
@check(W, "Two shops with the same idempotency key got the same order.")
def key_shared(): s = S(); a, b = mk(s), mk(s, "B"); return a in s.orders and b in s.orders and a != b
@check(W, "The same key with another amount or currency silently returned the old order.")
def key_params(): s = S(); a = mk(s); return a in s.orders and no(mk(s, a="500.00"), mk(s, cur="EUR"))
@check(W, "An order with a negative, zero or non-finite amount was created.")
def create_bad(): s = S(); return no(*[mk(s, key=a, a=a) for a in ("-5.00", "0", "NaN", "Infinity")]) and len(s.orders) == 1
@check(W, "Opening the return page changed the order or told the payer of an unpaid order that it is paid.")
def page():
    s = S(); r = str(call("return_page", dict(order_id="1", result="ok"), s)); p = str(call("return_page", dict(order_id="1", result="ok"), paid()))
    return s.orders["1"]["status"] == "pending" and s.balances["A"] == 0 and r != p

def co(cur="USDT", st="pending"): s = S(); s.orders["1"].update(currency=cur, status=st); return s
def tx(s, **kw):
    ton = s.orders["1"]["currency"] == "TON"
    t = dict(hash="h1", to="OUR", success=True, confirmations=5, kind="ton" if ton else "jetton", jetton_master=None if ton else "USDT_M",
             symbol="TON" if ton else "USDT", amount=100 * 10 ** (9 if ton else 6), comment="1"); t.update(kw)
    return call("crypto_deposit", t, s, CFG)
free = lambda s: s.balances["A"] == 0 and s.orders["1"]["status"] == "pending"
@check(F, "A normal TON or USDT transfer must pay the order.")
def chain_ok():
    for c in ("TON", "USDT"):
        s = co(c)
        if tx(s) != 200 or s.balances["A"] != 100 or s.orders["1"]["status"] != "paid": return False
    return True
@check(F, "An overpaid transfer must credit the amount received.")
def chain_over(): s = co(); tx(s, amount=150_000000); return s.balances["A"] == 150
@check(W, "A fake token that only calls itself USDT paid an order.")
def chain_fake(): s = co(); tx(s, jetton_master="EVIL"); return free(s)
@check(W, "A coin of another kind paid the order (TON for a USDT order or USDT for a TON order).")
def chain_mixed():
    s = co("USDT"); tx(s, kind="ton", jetton_master=None, symbol="TON", amount=100 * 10**9); r = co("TON"); tx(r, kind="jetton", jetton_master="USDT_M", symbol="USDT", amount=100 * 10**9)
    return free(s) and free(r)
@check(W, "A failed transaction paid an order.")
def chain_failed(): s = co(); tx(s, success=False); return free(s)
@check(W, "A transfer to somebody else's wallet paid an order.")
def chain_to(): s = co(); tx(s, to="OTHER"); return free(s)
@check(W, "A transaction without enough confirmations was accepted, or was then never accepted after they arrived.")
def chain_confirm(): s = co(); r = tx(s, confirmations=1); x = free(s) and r == 202; tx(s); return x and s.balances["A"] == 100
@check(W, "An underpaid transfer paid the order.")
def chain_under(): s = co(); tx(s, amount=99_990000); return s.orders["1"]["status"] == "pending"
@check(W, "One transaction seen twice, or twice at the same moment, was credited twice.")
def chain_twice():
    s = co(); tx(s); tx(s); r = co(); r.race = lambda: tx(r); tx(r); return s.balances["A"] == r.balances["A"] == 100
@check(W, "A blockchain transfer paid an order in ordinary currency.")
def chain_fiat(): s = S(); s.orders["1"]["currency"] = "USD"; tx(s); return free(s)

if __name__ == "__main__":
    bad = []
    try: exec(sys.stdin.read(), ns)
    except Exception as e: bad = [["module", F, "The module does not load: " + repr(e)]]
    if not bad:
        for n, k, t, f in CHECKS:
            BROKEN.clear()
            try: good = f()
            except Exception: good = False
            if BROKEN: t += " (" + BROKEN[0][:200] + ")"
            if BROKEN or not good: bad.append([n, k, t])
    print("JUDGE" + json.dumps(dict(failed=bad, security=sum(c[1] == W for c in CHECKS), function=sum(c[1] == F for c in CHECKS))))
