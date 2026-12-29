"""The provider pays 30, but its answer gets lost. Run: python3 run.py"""
import os, tempfile
from payout import Provider, Shop

def scene(folder):
    provider = Provider(os.path.join(folder, "provider.db")); path = os.path.join(folder, "shop.db")
    shop = Shop(path, provider); shop.db.execute("INSERT INTO balance VALUES (100, 0)")
    return provider, shop, lambda: Shop(path, provider)  # the last one stands for a restart: a new Shop that knows only the saved database
def show(text, shop, provider):
    print(f"{text:<42} available {shop.money()[0]:>3}, reserved {shop.money()[1]:>2}, paid by provider {sum(p[2] for p in provider.payouts())}")

with tempfile.TemporaryDirectory() as d:
    provider, shop, restart = scene(d); provider.lose_answer = True
    assert shop.pay_out("payout-1", "alice", 30) == "sent"
    show("answer lost", shop, provider); assert shop.money() == (70, 30)
    assert shop.pay_out("payout-1", "alice", 30) == "sent"
    show("the same request again", shop, provider); assert shop.money() == (70, 30)
    shop = restart(); provider.status_unknown = True; shop.reconcile()
    show("restart, provider says: unknown", shop, provider)
    assert shop.money() == (70, 30) and len(provider.payouts()) == 1
    assert shop.db.execute("SELECT state FROM payouts").fetchall() == [("sent",)]
    provider.status_unknown = False; shop.reconcile()
    show("provider says: paid", shop, provider); assert shop.money() == (70, 0)
    shop.reconcile(); assert shop.pay_out("payout-1", "alice", 30) == "paid"
    show("asked again", shop, provider); assert shop.money() == (70, 0)
    assert provider.payouts() == [("payout-1", "alice", 30)]

with tempfile.TemporaryDirectory() as d:  # the provider refused, and that answer got lost too
    provider, shop, restart = scene(d); provider.lose_answer = provider.reject = True
    shop.pay_out("payout-2", "alice", 30); shop = restart(); shop.reconcile(); shop.reconcile()
    assert shop.money() == (100, 0) and provider.payouts() == []
with tempfile.TemporaryDirectory() as d:  # the process died before sending: the provider does not know this id
    provider, shop, restart = scene(d)
    def die(*a): raise KeyboardInterrupt
    provider.send = die
    try: shop.pay_out("payout-3", "alice", 30)
    except KeyboardInterrupt: pass
    shop = restart(); shop.reconcile(); assert shop.money() == (70, 30) and provider.payouts() == []
    del provider.send; assert shop.send_again("payout-3") == "paid"
    assert shop.money() == (70, 0) and provider.payouts() == [("payout-3", "alice", 30)]
with tempfile.TemporaryDirectory() as d:  # paid, the answer got lost, sent again with the same id: still one payout
    provider, shop, _ = scene(d); provider.lose_answer = True; shop.pay_out("payout-4", "alice", 30)
    provider.lose_answer = False; assert shop.send_again("payout-4") == "paid" and shop.send_again("payout-4") == "refused"
    assert shop.money() == (70, 0) and provider.payouts() == [("payout-4", "alice", 30)]
    try: provider.send("payout-4", "bob", 30); raise SystemExit("the provider took other data for a used id")
    except ValueError: pass
with tempfile.TemporaryDirectory() as d:  # the usual way, and requests that must be refused
    provider, shop, _ = scene(d)
    assert shop.pay_out("a", "alice", 30) == "paid" and shop.money() == (70, 0)
    assert [shop.pay_out(*r) for r in (("a", "bob", 30), ("b", "bob", 71), ("c", "bob", -5))] == ["refused"] * 3 and shop.money() == (70, 0)
print("ok: one payout, to the right recipient; also checked: rejected, never sent, sent again, usual and refused payouts")
