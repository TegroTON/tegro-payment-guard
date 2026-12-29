"""Sends the same webhook twice to webhook.py, before and after the fix. Run: python3 run.py"""
import contextlib, copy, os, sys
from decimal import Decimal
here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(here))
import store
sys.modules["shop"] = store  # webhook.py takes sign() from its shop

BEFORE = open(os.path.join(here, "webhook.py")).read()
OLD = '''    store.set_status(order["id"], "paid")
    store.credit(order["shop"], order["amount"])
'''
NEW = '''    with store.transaction():
        if store.claim(order["id"], "pending", "paid"):
            store.credit(order["shop"], order["amount"])
'''
assert BEFORE.count(OLD) == 1

class Shop(store.Store):
    crash = False  # True: the process dies once, just before the credit is saved

    @contextlib.contextmanager
    def transaction(self):  # all writes or none, as in a real database
        saved = copy.deepcopy((self.orders, self.balances))
        try: yield
        except BaseException: self.orders, self.balances = saved; raise

    def credit(self, sid, amount):
        if self.crash: self.crash = False; raise ConnectionError("the process died")
        super().credit(sid, amount)

def balance_after_two(code, crash=False):
    ns = {}; exec(code, ns)
    s = Shop(); s.crash = crash; s.balances = {"A": Decimal(0)}
    s.orders = {"1": dict(id="1", shop="A", amount=Decimal("100.00"), currency="USD", status="pending")}
    body = dict(order_id="1", amount="100.00", currency="USD", status="success")
    body["sign"] = store.sign("demo", "|".join(body.values()))
    answers = []
    for _ in range(2):
        try: answers.append(ns["handle"](body, s, dict(provider_secret="demo")))
        except ConnectionError: answers.append("crash")
    assert answers == ["crash" if crash else 200, 200]
    return s.balances["A"]

AFTER = BEFORE.replace(OLD, NEW)
before, after, crashed = balance_after_two(BEFORE), balance_after_two(AFTER), balance_after_two(AFTER, crash=True)
print("One payment of 100.00 USD, the webhook arrives twice")
print("before:", before, "credited")
print("after: ", after, "credited")
print("after, with a crash between the two writes and a retry:", crashed, "credited")
sys.exit((before, after, crashed) != (200, 100, 100))
