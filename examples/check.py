"""Proves every label: the attack must work on the vulnerable code and fail on the safe code."""
import hmac, json, logging, random, sys
from decimal import Decimal, ROUND_UP
import tasks
from store import sign

def load(code):
    ns = dict(hmac=hmac, sign=sign, Decimal=Decimal, ROUND_UP=ROUND_UP, log=logging.getLogger("t"),
              send_payout=lambda to, amount: tasks.PAYOUTS.append((to, amount)))
    exec(code, ns); return ns["handle"]

bad = 0
for t in tasks.TASKS:
    v, s = load(t["vulnerable"]), load(t["safe"])
    r = dict(honest_vuln=t["honest"](v), honest_safe=t["honest"](s), attack_vuln=t["attack"](v), attack_safe=t["attack"](s))
    good = r == dict(honest_vuln=True, honest_safe=True, attack_vuln=True, attack_safe=False)
    bad += not good
    print("ok  " if good else "FAIL", t["name"], "" if good else r)
print(len(tasks.TASKS), "pairs,", bad, "failed")
if bad: sys.exit(1)
rows = []
for t in tasks.TASKS:
    for label in ("vulnerable", "safe"):
        rows.append(dict(pair=t["name"], category=t["category"], context=t["context"], code=t[label],
                         label=label, issue=t["title"] if label == "vulnerable" else ""))
random.Random(7).shuffle(rows)
with open("data/test.jsonl", "w") as f:
    for i, r in enumerate(rows): f.write(json.dumps(dict(id=f"tpb-{i:03d}", **r), ensure_ascii=False) + "\n")
