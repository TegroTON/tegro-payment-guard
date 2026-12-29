"""24 reviews: 12 tasks, one model, with and without the skill.
python3 run.py review   asks the model (Claude Code CLI), writes answers.json
python3 run.py blind    prints the shuffled answers for the grader, without the mode
python3 run.py report   prints the tables from answers.json and grades.json"""
import concurrent.futures, hashlib, json, os, random, re, subprocess, sys, tempfile
from tasks import T
here = os.path.dirname(os.path.abspath(__file__)); os.chdir(here)
MODEL = "claude-sonnet-5-6"
PROMPT = """Review this payment code before release. Look for defects that lose or create money, credit money that was not received, or let someone take another's money.
Rely on the context: what it guarantees is true. Do not report style, missing features or advice without a concrete money scenario.
Describe each defect with its scenario. End with exactly one line: `VERDICT: BUG` if you would block the release because of such a defect, otherwise `VERDICT: OK`.

"""
SKILL = open("../../skills/tegro-payment-guard/SKILL.md").read()
RUNS = [(n, v, m) for n in T for v in ("bad", "good") for m in ("plain", "skill")]

def review(run):
    name, version, mode = run
    prompt = ("Use this skill for the review:\n\n" + SKILL + "\n\n" if mode == "skill" else "") + PROMPT + "Context:\n" + T[name]["context"] + "\n\nCode:\n```python\n" + T[name][version] + "\n```\n"
    for _ in range(2):  # a second try only after a technical failure
        with tempfile.TemporaryDirectory() as empty:  # nothing of the repository is visible
            try: o = json.loads(subprocess.run(["claude", "-p", "--tools=", "--safe-mode", "--no-session-persistence", "--output-format", "json", "--model", MODEL],
                                               input=prompt, capture_output=True, text=True, cwd=empty, timeout=300).stdout)
            except (subprocess.TimeoutExpired, ValueError): continue
        verdict = re.findall(r"VERDICT: (BUG|OK)", o.get("result") or "")
        if verdict and not o.get("is_error"):
            u = o["usage"]
            return dict(task=name, version=version, mode=mode, verdict=verdict[-1], seconds=round(o["duration_ms"] / 1000, 1), models=sorted(o.get("modelUsage", {})),
                        tokens_in=sum(u.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")), tokens_out=u["output_tokens"], answer=o["result"])
    return dict(task=name, version=version, mode=mode, verdict="FAILED", seconds=0, models=[], tokens_in=0, tokens_out=0, answer="")

def key(a): return hashlib.sha256((a["task"] + a["version"] + a["mode"]).encode()).hexdigest()[:8]
def main(what):
    if what == "review":
        random.Random(20261229).shuffle(RUNS)
        with concurrent.futures.ThreadPoolExecutor(6) as pool: answers = list(pool.map(review, RUNS))
        json.dump(dict(model=MODEL, skill_sha256=hashlib.sha256(SKILL.encode()).hexdigest(), answers=answers), open("answers.json", "w"), indent=1, ensure_ascii=False)
        print(len(answers), "answers,", sum(a["verdict"] == "FAILED" for a in answers), "failed"); return
    A = json.load(open("answers.json"))["answers"]
    if what == "blind":  # only the tasks with a defect: did the review name this defect?
        for a in sorted((a for a in A if a["version"] == "bad"), key=key): print(f"##### ANSWER {key(a)}\nEXPECTED DEFECT: {T[a['task']]['expected']}\nREVIEW:\n{a['answer']}\n")
        return
    G = json.load(open("grades.json"))
    won = lambda a: a["verdict"] == "BUG" and G[key(a)] if a["version"] == "bad" else a["verdict"] == "OK"
    print("| | Without the skill | With the skill |\n|---|---|---|")
    rows = {m: [a for a in A if a["mode"] == m] for m in ("plain", "skill")}
    def line(text, f): print(f"| {text} | {f(rows['plain'])} | {f(rows['skill'])} |")
    line("Defects found with the right explanation", lambda r: f"{sum(won(a) for a in r if a['version'] == 'bad')} of 6")
    line("False alarms on correct code", lambda r: f"{sum(a['verdict'] == 'BUG' for a in r if a['version'] == 'good')} of 6")
    line("Technical failures", lambda r: sum(a["verdict"] == "FAILED" for a in r))
    line("Time, all 12 reviews", lambda r: f"{sum(a['seconds'] for a in r):.0f} s")
    line("Tokens in / out", lambda r: f"{sum(a['tokens_in'] for a in r)} / {sum(a['tokens_out'] for a in r)}")
    print("\n| Task | Code | Without | With | Skill |\n|---|---|---|---|---|")
    for n in T:
        for v in ("bad", "good"):
            p, s = (next(won(a) for a in rows[m] if (a["task"], a["version"]) == (n, v)) for m in ("plain", "skill"))
            print(f"| {n} | {'defect' if v == 'bad' else 'correct'} | {'right' if p else 'wrong'} | {'right' if s else 'wrong'} | {'same' if p == s else 'helped' if s else 'hurt'} |")
if __name__ == "__main__": main(sys.argv[1])
