# Webhook from the payment provider. `body` is the parsed JSON, all values are strings. A valid webhook means the provider received `amount` for `order_id`. The provider repeats a webhook until it gets 200.
# store.set_status and store.credit are plain writes, each saved at once.
import hmac
from decimal import Decimal
from shop import sign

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
    store.set_status(order["id"], "paid")
    store.credit(order["shop"], order["amount"])
    return 200