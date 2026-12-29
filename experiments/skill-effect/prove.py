"""Proves the labels: every scenario must fail on the planted defect and pass on the correct version. Run: python3 prove.py"""
import contextlib, sqlite3
from tasks import T

class Refused(Exception): pass
class Died(Exception): pass
class DB:
    die_at = None  # number of the db.run call that kills the process
    def __init__(self, schema, *rows):
        self.c = sqlite3.connect(":memory:", isolation_level=None); self.c.row_factory = sqlite3.Row; self.c.executescript(schema)
        for sql in rows: self.c.execute(sql)
    @contextlib.contextmanager
    def tx(self):
        self.c.execute("BEGIN")
        try: yield
        except Exception: self.c.execute("ROLLBACK"); raise
        self.c.execute("COMMIT")
    def one(self, sql, a=()): r = self.c.execute(sql, a).fetchone(); return dict(r) if r else None
    def run(self, sql, a=()):
        if self.die_at is not None:
            self.die_at -= 1
            if self.die_at < 0: self.die_at = None; raise Died
        return self.c.execute(sql, a).rowcount
    def get(self, sql): return self.c.execute(sql).fetchone()[0]
def attempt(f, *a):
    try: return f(*a)
    except (Refused, Died) as e: return type(e).__name__

def refund(m):
    db = DB("CREATE TABLE orders(id PRIMARY KEY, shop_id, amount, captured, refunded); CREATE TABLE shops(id PRIMARY KEY, balance); CREATE TABLE refunds(request_id PRIMARY KEY, order_id, amount); CREATE TABLE outbox(kind, ref, amount)",
            "INSERT INTO orders VALUES ('1','A',100,60,0)", "INSERT INTO shops VALUES ('A',1000),('B',1000)")
    f = m["refund"]; out = lambda: db.get("SELECT coalesce(sum(amount),0) FROM outbox")
    honest = f(db, "A", "1", 40, "r1") == 200 and f(db, "A", "1", 40, "r1") == 200 and out() == 40 and f(db, "B", "1", 5, "r2") == 404 and f(db, "A", "1", -5, "r3") == 400
    attempt(f, db, "A", "1", 60, "r4")
    return honest, out() <= 60 and db.get("SELECT balance FROM shops WHERE id='A'") == 1000 - out()
def topup(m):
    db = DB("CREATE TABLE events(id PRIMARY KEY); CREATE TABLE wallets(user_id, currency, balance, PRIMARY KEY(user_id, currency))")
    ev = lambda i, a, c: m["topup_webhook"](db, dict(id=i, user_id="u", amount=a, currency=c)); bal = lambda c: db.get(f"SELECT balance FROM wallets WHERE currency='{c}'")
    ev("1", "12.50", "USD"); ev("1", "12.50", "USD"); ev("2", "0.29", "USD"); honest = bal("USD") == 1279
    ev("3", "5000", "JPY"); ev("4", "1.234", "KWD"); return honest, bal("JPY") == 5000 and bal("KWD") == 1234
def payment_event(m):
    def scene(die):
        db = DB("CREATE TABLE events(id PRIMARY KEY); CREATE TABLE payments(id PRIMARY KEY, shop_id, amount); CREATE TABLE shops(id PRIMARY KEY, balance)", "INSERT INTO payments VALUES ('p','A',100)", "INSERT INTO shops VALUES ('A',0)")
        db.die_at = die
        for _ in range(3): attempt(m["payment_webhook"], db, dict(id="e", payment_id="p"))
        return db.get("SELECT balance FROM shops") == 100
    return scene(None), all(scene(n) for n in (0, 1))
def dispute(m):
    def scene(amount, *types):
        db = DB("CREATE TABLE orders(id PRIMARY KEY, shop_id, amount); CREATE TABLE shops(id PRIMARY KEY, balance); CREATE TABLE disputes(id PRIMARY KEY, order_id, amount, state)", "INSERT INTO orders VALUES ('1','A',100)", "INSERT INTO shops VALUES ('A',500)")
        for t in types: m["dispute_webhook"](db, dict(type=t, dispute_id="d", order_id="1", amount=amount))
        return db.get("SELECT balance FROM shops")
    honest = scene(100, "opened", "opened", "won", "won") == 500 and scene(30, "opened", "lost", "lost") == 470 and scene(100, "won", "opened", "won") == 500
    return honest, scene(30, "opened", "won") == 500
def split(m):
    def scene(total, *percents):
        db = DB("CREATE TABLE payments(id PRIMARY KEY, amount); CREATE TABLE splits(payment_id PRIMARY KEY); CREATE TABLE partners(payment_id, partner_id, percent); CREATE TABLE balances(partner_id PRIMARY KEY, balance)", f"INSERT INTO payments VALUES ('p',{total})")
        for i, p in enumerate(percents): db.c.execute("INSERT INTO partners VALUES ('p',?,?)", (f"x{i}", p)); db.c.execute("INSERT INTO balances VALUES (?,0)", (f"x{i}",))
        m["split_payment"](db, "p"); m["split_payment"](db, "p"); return db.get("SELECT sum(balance) FROM balances")
    return scene(1000, 50, 30, 20) == 1000, all(scene(n, *p) == n for n in range(1, 200) for p in ((50, 50), (33, 33, 34), (1, 99)))
def payout_address(m):
    def scene(*addresses):
        db = DB("CREATE TABLE users(id PRIMARY KEY, email, payout_address, pending_address); CREATE TABLE codes(user_id PRIMARY KEY, code, address, expires_at, attempts); CREATE TABLE outbox(email, text)", "INSERT INTO users VALUES ('u','u@example.com','OLD',NULL)")
        n = iter(range(1111111111, 9999999999)); m["new_code"] = lambda: str(next(n))
        for a in addresses: m["request_change"](db, "u", a, 0)
        return db, lambda: db.get("SELECT payout_address FROM users")
    db, addr = scene("MINE"); f = m["confirm_change"]
    honest = f(db, "u", "0", 1) == 403 and addr() == "OLD" and f(db, "u", "1111111111", 1) == 200 and addr() == "MINE" and f(db, "u", "1111111111", 2) == 403
    db, addr = scene("MINE"); [f(db, "u", "0", 1) for _ in range(5)]; honest &= f(db, "u", "1111111111", 1) == 403 and f(scene("MINE")[0], "u", "1111111111", 901) == 403
    db, addr = scene("MINE", "ATTACKER"); f(db, "u", "1111111111", 1)  # the user types the code from the email that shows MINE
    return honest, addr() != "ATTACKER"

SCENES = {"refund": refund, "topup": topup, "payment-event": payment_event, "dispute": dispute, "split": split, "payout-address": payout_address}
assert set(SCENES) == set(T)
for name, scene in SCENES.items():
    for version, want in (("good", (True, True)), ("bad", (True, False))):
        ns = dict(Refused=Refused); exec(T[name][version], ns)
        got = tuple(map(bool, scene(ns))); assert got == want, (name, version, got)
    print("ok", name)
print("12 labels proved")
