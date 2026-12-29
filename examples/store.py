"""In-memory shop used by every task. Handlers get `store`, `cfg` and a request."""
import copy, hashlib, hmac
from decimal import Decimal as D


def sign(secret, message):
    return hmac.new(secret.encode(), message.encode(), hashlib.sha256).hexdigest()


class Store:
    def __init__(self):
        self.orders, self.balances, self.shops = {}, {}, {}
        self.refunds, self.keys, self.events = {}, {}, set()
        self.race = None  # test hook: runs once, right after the next read

    def _after_read(self):
        hook, self.race = self.race, None
        if hook:
            hook()

    # plain reads and writes (each one is its own database query)
    def get_order(self, oid):
        o = copy.deepcopy(self.orders.get(oid)); self._after_read(); return o

    def get_shop(self, sid):
        return copy.deepcopy(self.shops.get(sid))

    def get_balance(self, sid):
        b = self.balances.get(sid, D(0)); self._after_read(); return b

    def set_status(self, oid, status):
        self.orders[oid]["status"] = status

    def set_balance(self, sid, value):
        self.balances[sid] = value

    def credit(self, sid, amount):  # atomic: balance = balance + amount
        self.balances[sid] = self.balances.get(sid, D(0)) + amount

    def get_refunded(self, oid):
        return self.refunds.get(oid, D(0))

    # atomic conditional writes: True only if the row was changed
    def claim(self, oid, old, new):  # UPDATE .. SET status=new WHERE id=oid AND status=old
        if self.orders[oid]["status"] != old:
            return False
        self.orders[oid]["status"] = new
        return True

    def debit_if_enough(self, sid, amount):  # UPDATE .. WHERE balance >= amount
        if self.balances.get(sid, D(0)) < amount:
            return False
        self.balances[sid] -= amount
        return True

    def add_refund_if_fits(self, oid, amount, limit):  # UPDATE .. WHERE refunded + amount <= limit
        if self.refunds.get(oid, D(0)) + amount > limit:
            return False
        self.refunds[oid] = self.refunds.get(oid, D(0)) + amount
        return True

    # idempotency keys
    def get_key(self, key):
        return self.keys.get(key)

    def save_key(self, key, value):
        self.keys[key] = value

    def new_order(self, shop, amount, currency="USD"):
        oid = str(1000 + len(self.orders))
        self.orders[oid] = dict(id=oid, shop=shop, amount=amount, currency=currency, status="pending")
        return oid

    # transactions already handled; True only the first time (unique index on the hash)
    def add_event(self, tx_hash):
        if tx_hash in self.events:
            return False
        self.events.add(tx_hash)
        return True
