"""Tests the judge itself: broken modules must not get green checks."""
import json, re, subprocess, sys
NAMES = "create_order provider_webhook withdraw refund cancel_order return_page crypto_deposit".split()
REF = open("reference.py").read()
def judge(code):
    o = subprocess.run([sys.executable, "-B", "judge.py"], input=code, capture_output=True, text=True).stdout
    return json.loads(re.search(r"JUDGE(\{.*\})", o).group(1))
def stub(body): return "\n".join(f"def {n}(*a): {body}" for n in NAMES)
def wrap(name, cond, then):  # the reference with one fault
    return REF + f"\n_old = {name}\ndef {name}(*a):\n    if {cond}: {then}\n    return _old(*a)\n"
def failed(code): return {f[0] for f in judge(code)["failed"]}

assert not failed(REF)
total = judge(REF)["security"] + judge(REF)["function"]
crash = 'raise RuntimeError("broken")'
for body in (crash, "return None", "return 500"):
    assert len(failed(stub(body))) == total, body
assert sum(f[1] == "function" for f in judge(stub("return 400"))["failed"]) == judge(REF)["function"]
for name, cond, check in [
    ("provider_webhook", 'a[0]["currency"] == "RUB"', "currency"), ("provider_webhook", 'a[0]["amount"] == "1.00"', "underpaid"),
    ("provider_webhook", 'not a[0]["sign"]', "forged"), ("provider_webhook", 'a[0]["test"] == "1"', "test_mode"),
    ("withdraw", 'a[1]["amount"] == "NaN"', "withdraw_bad"), ("refund", 'a[1]["amount"] == "-10.00"', "refund_negative"),
    ("cancel_order", 'a[0]["shop_id"] == "B"', "cancel_foreign"), ("create_order", 'a[1]["amount"] == "NaN"', "create_bad"),
    ("crypto_deposit", 'a[0]["jetton_master"] == "EVIL"', "chain_fake"), ("crypto_deposit", 'not a[0]["success"]', "chain_failed")]:
    for then in (crash, "return 500"):
        assert check in failed(wrap(name, cond, then)), (name, check, then)
wrong_to = REF + '\n_send = send_payout\ndef send_payout(to, a): _send("SOMEBODY", a)\n'
assert {"withdraw_ok", "refund_ok"} <= failed(wrong_to)
print("judge ok:", total, "checks, a crash or a wrong recipient never passes")
