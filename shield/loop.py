"""python3 loop.py <name> <run> <command..> - the model writes the module, gets the check report, fixes it; up to 4 versions."""
import inspect, json, os, re, subprocess, sys, tempfile, store
SB = '(version 1)(allow default)(deny network*)(deny file-write*)(deny process-fork)'
def judge(code):
    try: r = subprocess.run(["sandbox-exec", "-p", SB, sys.executable, "-B", "judge.py"], input=code, capture_output=True, text=True, timeout=30, env={"PATH": "/usr/bin:/bin"})
    except subprocess.TimeoutExpired: return dict(failed=[["module", "function", "The module hangs."]], security=0, function=0)
    m = re.search(r"JUDGE(\{.*\})", r.stdout)
    return json.loads(m.group(1)) if m else dict(failed=[["module", "function", "No result: " + r.stderr[-300:]]], security=0, function=0)
if __name__ == "__main__":
    name, run, cmd = sys.argv[1], sys.argv[2], sys.argv[3:]
    os.chdir(os.path.dirname(os.path.abspath(__file__))); os.makedirs("runs", exist_ok=True)  # before the model is asked
    skill = open("../skills/tegro-payment-guard/SKILL.md").read() + "\n\n" if run.startswith("skill") else ""  # run "skill1": the model gets the Tegro skill first
    base = skill + open("spec.md").read() + "\nThe store:\n```python\n" + inspect.getsource(store.Store).replace("  # test hook: runs once, right after the next read", "") + "```\n\nDo not use tools or files. Answer with ONLY one ```python block with the complete module.\n"
    path = f"runs/{name}.{run}.json"; hist = json.load(open(path)) if os.path.exists(path) else []
    while len(hist) < 4 and not (hist and not hist[-1]["failed"]):
        p = base
        if hist: p += "\nYour previous version:\n```python\n" + hist[-1]["code"] + "\n```\nThe security check reports:\n" + "\n".join("- " + f[2] for f in hist[-1]["failed"]) + "\nFix the module."
        code = None
        for _ in range(3):
            with tempfile.TemporaryDirectory() as d:
                try: o = subprocess.run([p if c == "{}" else c for c in cmd], stdin=subprocess.DEVNULL if "{}" in cmd else None, input=None if "{}" in cmd else p, capture_output=True, text=True, cwd=d, timeout=280).stdout
                except subprocess.TimeoutExpired: continue
            b = [x for x in re.findall(r"```(?:python)?\n(.*?)```", o, re.S) if "def provider_webhook" in x]
            if b: code = b[-1]; break
        if code is None: print(name, run, "no answer"); break
        hist.append(dict(code=code, **judge(code))); json.dump(hist, open(path, "w"), indent=1)
        print(name, run, "v" + str(len(hist)), [f[0] for f in hist[-1]["failed"]], flush=True)
