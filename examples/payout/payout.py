"""A payout whose answer can get lost. Two separate databases: the shop's and the provider's."""
import contextlib, sqlite3

class AnswerLost(Exception): pass

class Provider:
    """Local stand-in for a payment provider. It guarantees three things; check that yours does too:
    1. one id is paid at most once, a repeat with the same data changes nothing, other data are refused;
    2. status(id) tells the truth: "paid", "rejected" or "unknown";
    3. "unknown" means "ask later", not "was not paid"."""
    def __init__(self, path):
        self.db = sqlite3.connect(path, isolation_level=None)
        self.db.execute("CREATE TABLE IF NOT EXISTS sent (id TEXT PRIMARY KEY, recipient TEXT, amount INTEGER, state TEXT)")
        self.lose_answer = self.status_unknown = self.reject = False

    def send(self, id, recipient, amount):
        self.db.execute("INSERT OR IGNORE INTO sent VALUES (?, ?, ?, ?)", (id, recipient, amount, "rejected" if self.reject else "paid"))
        saved = self.db.execute("SELECT recipient, amount, state FROM sent WHERE id = ?", (id,)).fetchone()
        if saved[:2] != (recipient, amount): raise ValueError("this id belongs to another payout")
        if self.lose_answer: raise AnswerLost
        return saved[2]

    def status(self, id):
        row = self.db.execute("SELECT state FROM sent WHERE id = ?", (id,)).fetchone()
        return "unknown" if self.status_unknown or row is None else row[0]

    def payouts(self): return self.db.execute("SELECT id, recipient, amount FROM sent WHERE state = 'paid'").fetchall()

class Shop:
    def __init__(self, path, provider):
        self.db, self.provider = sqlite3.connect(path, isolation_level=None), provider
        self.db.execute("CREATE TABLE IF NOT EXISTS balance (available INTEGER CHECK (available >= 0), reserved INTEGER CHECK (reserved >= 0))")
        self.db.execute("CREATE TABLE IF NOT EXISTS payouts (id TEXT PRIMARY KEY, recipient TEXT, amount INTEGER, state TEXT)")

    @contextlib.contextmanager
    def tx(self):
        self.db.execute("BEGIN IMMEDIATE")
        try: yield
        except BaseException: self.db.execute("ROLLBACK"); raise
        self.db.execute("COMMIT")

    def pay_out(self, id, recipient, amount):
        """`id` is permanent: a repeated click or request brings the same one."""
        if type(amount) is not int or amount <= 0: return "refused"
        with self.tx():  # the operation and the reserve are saved together, before anything is sent
            old = self.db.execute("SELECT recipient, amount, state FROM payouts WHERE id = ?", (id,)).fetchone()
            if old: return old[2] if old[:2] == (recipient, amount) else "refused"
            if not self.db.execute("UPDATE balance SET available = available - ?1, reserved = reserved + ?1 WHERE available >= ?1", (amount,)).rowcount:
                return "refused"
            self.db.execute("INSERT INTO payouts VALUES (?, ?, ?, 'sent')", (id, recipient, amount))
        try: result = self.provider.send(id, recipient, amount)
        except AnswerLost: return "sent"  # paid or not? Nobody knows yet, so change nothing
        return self.finish(id, result)

    def reconcile(self):
        """Run after a restart and regularly. Never sends money, only asks."""
        for (id,) in self.db.execute("SELECT id FROM payouts WHERE state = 'sent'").fetchall():
            self.finish(id, self.provider.status(id))

    def send_again(self, id):
        """For a payout that stays "unknown", for example because the process died before sending. Same id, same data:
        safe only because the provider pays one id once (guarantee 1). Without that guarantee a person must check first."""
        row = self.db.execute("SELECT recipient, amount FROM payouts WHERE id = ? AND state = 'sent'", (id,)).fetchone()
        if row is None: return "refused"
        try: return self.finish(id, self.provider.send(id, *row))
        except AnswerLost: return "sent"

    def finish(self, id, result):
        if result not in ("paid", "rejected"): return "sent"
        with self.tx():
            if self.db.execute("UPDATE payouts SET state = ? WHERE id = ? AND state = 'sent'", (result, id)).rowcount:  # only once
                amount, = self.db.execute("SELECT amount FROM payouts WHERE id = ?", (id,)).fetchone()
                self.db.execute("UPDATE balance SET reserved = reserved - ?1, available = available + ?2", (amount, amount if result == "rejected" else 0))
        return result

    def money(self): return self.db.execute("SELECT available, reserved FROM balance").fetchone()
