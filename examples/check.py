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
# Published ids never change: known rows keep their place, new pairs go to the end.
PATH = "data/test.jsonl"
known = [(r["pair"], r["label"]) for r in map(json.loads, open(PATH))]
by_name = {t["name"]: t for t in tasks.TASKS}
new = [(n, label) for n in by_name for label in ("vulnerable", "safe") if (n, label) not in known]
random.Random(7).shuffle(new)
first = {}  # code -> id of the first row with exactly this code
lines = []
for i, (name, label) in enumerate(known + new):
    t, rid = by_name[name], f"tpb-{i:03d}"
    same = first.setdefault(t[label], rid)
    lines.append(json.dumps(dict(id=rid, pair=name, category=t["category"], context=t["context"], code=t[label], label=label,
                                 issue=t["title"] if label == "vulnerable" else "", same_code_as="" if same == rid else same), ensure_ascii=False) + "\n")
with open(PATH, "w") as f:
    f.writelines(lines)
