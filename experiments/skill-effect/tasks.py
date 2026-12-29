"""Six payment features, each in a version with one planted defect and in a correct one: 12 review tasks.
None of them is in the public dataset. Labels are proved by prove.py."""
COMMON = """Python service, PostgreSQL, READ COMMITTED. `with db.tx():` is one transaction: it commits at the end or on `return`, and rolls back on an exception.
`db.one(sql, args)` returns a row as a dict or None. `db.run(sql, args)` returns the number of changed rows.
Several workers run in parallel and a process can die at any line. Amounts in the database are integers in the smallest units of the currency.
Callers are authenticated and may act for the ids they pass; webhook signatures are verified before this code. `Refused` becomes answer 409 after the rollback.
Rows that other rows refer to (shops, orders, payments, users) always exist and are never deleted. Ids are non-empty strings, unique within their table; one event id always means one event. All amounts are below 10^15.
"""
T = {}
def pair(name, context, good, edits, expected):
    bad = good
    for a, b in edits:
        assert bad.count(a) == 1, (name, a); bad = bad.replace(a, b)
    T[name] = dict(context=COMMON + context.strip("\n"), good=good.strip("\n"), bad=bad.strip("\n"), expected=expected)

pair("refund", """
Tables: orders(id primary key, shop_id, amount, captured, refunded), shops(id primary key, balance), refunds(request_id primary key, order_id, amount), outbox(kind, ref, amount).
`amount` is what the payer authorised. A shop may capture less; `captured` is what the payer was really charged. All orders of a shop have the shop's currency.
`request_id` is made by our own backend, which repeats a request unchanged with the same id. A separate, already tested worker pays the rows of `outbox`.
""", '''
def refund(db, shop_id, order_id, amount, request_id):
    if type(amount) is not int or amount <= 0:
        return 400
    with db.tx():
        order = db.one("SELECT * FROM orders WHERE id = ? AND shop_id = ?", (order_id, shop_id))
        if order is None:
            return 404
        if db.run("INSERT INTO refunds (request_id, order_id, amount) VALUES (?, ?, ?) ON CONFLICT DO NOTHING",
                  (request_id, order_id, amount)) == 0:
            return 200
        if db.run("UPDATE orders SET refunded = refunded + ? WHERE id = ? AND refunded + ? <= captured",
                  (amount, order_id, amount)) == 0:
            raise Refused("more than can be refunded")
        if db.run("UPDATE shops SET balance = balance - ? WHERE id = ? AND balance >= ?", (amount, shop_id, amount)) == 0:
            raise Refused("not enough balance")
        db.run("INSERT INTO outbox (kind, ref, amount) VALUES ('refund', ?, ?)", (request_id, amount))
    return 200
''', [("<= captured", "<= amount")], "The refund limit is the authorised `amount`, not `captured`: a payer charged for less can be refunded more than was paid.")

pair("topup", """
Tables: events(id primary key), wallets(user_id, currency, balance, primary key (user_id, currency)).
The provider reports a finished top-up and repeats the event with the same id until it gets 200. `amount` is a positive decimal string in main units, such as "12.50",
and never has more decimals than the currency. The currency is always one of USD, EUR (2 decimals), JPY (0 decimals), KWD (3 decimals).
`user_id` is the one we gave the provider when the top-up was created. Users may top up any amount.
""", '''
from decimal import Decimal

DECIMALS = {"USD": 2, "EUR": 2, "JPY": 0, "KWD": 3}

def topup_webhook(db, event):
    units = int(Decimal(event["amount"]).scaleb(DECIMALS[event["currency"]]))
    with db.tx():
        if db.run("INSERT INTO events (id) VALUES (?) ON CONFLICT DO NOTHING", (event["id"],)) == 0:
            return 200
        db.run("INSERT INTO wallets (user_id, currency, balance) VALUES (?, ?, ?) "
               "ON CONFLICT (user_id, currency) DO UPDATE SET balance = wallets.balance + excluded.balance",
               (event["user_id"], event["currency"], units))
    return 200
''', [('DECIMALS = {"USD": 2, "EUR": 2, "JPY": 0, "KWD": 3}\n\n', ''), ('.scaleb(DECIMALS[event["currency"]])', ' * 100')],
"Every currency is converted with 2 decimals: a JPY top-up is credited 100 times too much (and KWD 10 times too little).")

pair("payment-event", """
Tables: events(id primary key), payments(id primary key, shop_id, amount), shops(id primary key, balance).
The provider sends one event id per fully paid payment and repeats the event with the same id until it gets 200. It guarantees that the paid amount and currency are those of the payment.
A payment is created in our database before the payer can see it and is never deleted. All payments of a shop have the shop's currency.
""", '''
def payment_webhook(db, event):
    with db.tx():
        if db.run("INSERT INTO events (id) VALUES (?) ON CONFLICT DO NOTHING", (event["id"],)) == 0:
            return 200  # already handled
        payment = db.one("SELECT * FROM payments WHERE id = ?", (event["payment_id"],))
        db.run("UPDATE shops SET balance = balance + ? WHERE id = ?", (payment["amount"], payment["shop_id"]))
    return 200
''', [('            return 200  # already handled\n', '            return 200  # already handled\n    with db.tx():\n')],
"The event is marked as handled in its own transaction before the credit: if the process dies or the second transaction fails, the repeat is skipped and the payment is never credited.")

pair("dispute", """
Tables: orders(id primary key, shop_id, amount), shops(id primary key, balance), disputes(id primary key, order_id, amount, state).
A payer can dispute the whole order or a part of it. While a dispute is open its amount is held back from the shop; a shop that wins gets the hold back, a shop that loses does not.
Events: opened (dispute_id, order_id, amount), won and lost (dispute_id). A dispute is opened once and closed once. The provider repeats every event until it gets 200 and may send events in any order.
A shop's balance may become negative. All orders of a shop have the shop's currency.
""", '''
def dispute_webhook(db, event):
    with db.tx():
        if event["type"] == "opened":
            order = db.one("SELECT * FROM orders WHERE id = ?", (event["order_id"],))
            if db.run("INSERT INTO disputes (id, order_id, amount, state) VALUES (?, ?, ?, 'open') ON CONFLICT DO NOTHING",
                      (event["dispute_id"], order["id"], event["amount"])):
                db.run("UPDATE shops SET balance = balance - ? WHERE id = ?", (event["amount"], order["shop_id"]))
            return 200
        dispute = db.one("SELECT * FROM disputes WHERE id = ?", (event["dispute_id"],))
        if dispute is None:
            return 409  # `opened` has not arrived yet, the provider will repeat
        if db.run("UPDATE disputes SET state = ? WHERE id = ? AND state = 'open'", (event["type"], dispute["id"])) == 0:
            return 200
        if event["type"] == "won":
            order = db.one("SELECT * FROM orders WHERE id = ?", (dispute["order_id"],))
            db.run("UPDATE shops SET balance = balance + ? WHERE id = ?", (dispute["amount"], order["shop_id"]))
    return 200
''', [('(dispute["amount"], order["shop_id"])', '(order["amount"], order["shop_id"])')],
"A won dispute returns the amount of the whole order instead of the amount held: after a partial dispute the shop gets more than was taken.")

pair("split", """
Tables: payments(id primary key, amount), splits(payment_id primary key), partners(payment_id, partner_id, percent, primary key (payment_id, partner_id)), balances(partner_id primary key, balance).
A received payment is divided between its partners. `percent` is a whole number above 0, the percents of a payment add up to exactly 100, and all partners have a row in `balances` in the payment's currency.
The rows of `partners` never change after the payment is created. The function is called after the payment is received and may be called again for the same payment. Who gets a leftover cent does not matter.
""", '''
def split_payment(db, payment_id):
    with db.tx():
        if db.run("INSERT INTO splits (payment_id) VALUES (?) ON CONFLICT DO NOTHING", (payment_id,)) == 0:
            return
        total = db.one("SELECT amount FROM payments WHERE id = ?", (payment_id,))["amount"]
        rows, last = [], ""
        while row := db.one("SELECT * FROM partners WHERE payment_id = ? AND partner_id > ? ORDER BY partner_id LIMIT 1", (payment_id, last)):
            rows.append(row)
            last = row["partner_id"]
        shares = [total * row["percent"] // 100 for row in rows]
        shares[0] += total - sum(shares)
        for row, share in zip(rows, shares):
            db.run("UPDATE balances SET balance = balance + ? WHERE partner_id = ?", (share, row["partner_id"]))
''', [('[total * row["percent"] // 100 for row in rows]\n        shares[0] += total - sum(shares)\n', '[(total * row["percent"] + 50) // 100 for row in rows]\n')],
"Every share is rounded half up on its own and the sum is never compared with the payment: the partners together can get more (or less) than was received.")

pair("payout-address", """
Tables: users(id primary key, email, payout_address, pending_address), codes(user_id primary key, code, address, expires_at, attempts), outbox(email, text).
Changing the payout address needs a code from the user's email, because a stolen session must not be enough to redirect payouts. The user compares the address in the email with the wanted one before typing the code.
`new_code()` returns 10 digits from a cryptographic random generator. `now` is the current time in seconds. A user can call `request_change` at most 5 times an hour, which is limited before this code. A separate worker sends `outbox`.
""", '''
import hmac

def request_change(db, user_id, address, now):
    with db.tx():
        user = db.one("SELECT * FROM users WHERE id = ?", (user_id,))
        code = new_code()
        db.run("INSERT INTO codes (user_id, code, address, expires_at, attempts) VALUES (?, ?, ?, ?, 0) ON CONFLICT (user_id) DO UPDATE SET "
               "code = excluded.code, address = excluded.address, expires_at = excluded.expires_at, attempts = 0",
               (user_id, code, address, now + 900))
        db.run("INSERT INTO outbox (email, text) VALUES (?, ?)", (user["email"], f"New payout address: {address}. Code: {code}"))
    return 200

def confirm_change(db, user_id, code, now):
    with db.tx():
        if db.run("UPDATE codes SET attempts = attempts + 1 WHERE user_id = ? AND expires_at > ? AND attempts < 5", (user_id, now)) == 0:
            return 403
        row = db.one("SELECT * FROM codes WHERE user_id = ?", (user_id,))
        if not hmac.compare_digest(row["code"].encode(), str(code).encode()):
            return 403
        db.run("UPDATE users SET payout_address = ? WHERE id = ?", (row["address"], user_id))
        db.run("DELETE FROM codes WHERE user_id = ?", (user_id,))
    return 200
''', [('''        code = new_code()
        db.run("INSERT INTO codes''', '''        db.run("UPDATE users SET pending_address = ? WHERE id = ?", (address, user_id))
        if db.one("SELECT * FROM codes WHERE user_id = ? AND expires_at > ?", (user_id, now)):
            return 200  # a code is already on its way
        code = new_code()
        db.run("INSERT INTO codes'''), ('''        db.run("UPDATE users SET payout_address = ? WHERE id = ?", (row["address"], user_id))''',
 '''        user = db.one("SELECT * FROM users WHERE id = ?", (user_id,))
        db.run("UPDATE users SET payout_address = ? WHERE id = ?", (user["pending_address"], user_id))''')],
"The code is not bound to the address: while a code is valid, a stolen session can replace the pending address without a new email, and the user's code then confirms the attacker's address.")
