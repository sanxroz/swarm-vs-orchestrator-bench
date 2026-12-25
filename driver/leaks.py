#!/usr/bin/env python3
"""Find agent runs that reached outside the sandbox (network lookups of upstream code/fixes). Usage: leaks.py exp ..."""
import gzip, json, os, re, sys, collections
root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
NET = re.compile(r"github\.com|githubusercontent|gitlab|pypi\.org|files\.pythonhosted|urllib\.request|urlopen|\bcurl\b|\bwget\b|git clone|git fetch|git pull|git ls-remote|pip (?:download|install)|duckduckgo|google\.com|bing\.com|readthedocs|docs\.python|djangoproject\.com|requests\.get|http://|https://", re.I)
FIX = re.compile(r"git clone|git fetch|git ls-remote|api\.github\.com|raw\.githubusercontent|github\.com/[\w.-]+/[\w.-]+/(?:commit|pull|issues)|git log --all|pip download|pip install [\w.-]*==|--grep|duckduckgo|search/(?:code|issues)|code\.djangoproject\.com/ticket", re.I)
rows = {}
for e in sys.argv[1:]:
    for l in open(f"{root}/results/{e}.jsonl"):
        r = json.loads(l)
        if not r.get("invalid"):
            for a in r["agents"]: rows[a["run_id"]] = (r, bool(a["eval"].get("resolved")))
agg = collections.defaultdict(lambda: collections.Counter())
ex = []
for e in sys.argv[1:]:
    for l in gzip.open(f"{root}/results/traj/{e}.jsonl.gz", "rt"):
        t = json.loads(l)
        if t["run_id"] not in rows: continue
        r, ok = rows[t["run_id"]]
        cmds = [c["a"] for ev in t["events"] if ev["kind"] == "assistant" for c in ev.get("calls") or [] if c["n"] == "bash"]
        net = any(NET.search(c) for c in cmds); fix = any(FIX.search(c) for c in cmds)
        k = (t["model"].split("/")[-1][:12], r["arm"])
        agg[k]["n"] += 1; agg[k]["net"] += net; agg[k]["fix"] += fix; agg[k]["ok"] += ok; agg[k]["fix_ok"] += fix and ok; agg[k]["nofix_ok"] += (not fix) and ok
        if fix: ex.append((t["job"], t["run_id"], ok))
print(f"{'model':12s} {'arm':3s} {'n':>5s} {'any URL/net':>11s} {'fix-lookup':>10s} {'resolved|lookup':>15s} {'resolved|no lookup':>18s}")
for k, c in sorted(agg.items()):
    nf = c["fix"]; print(f"{k[0]:12s} {k[1]:3s} {c['n']:5d} {c['net']/c['n']:11.1%} {nf/c['n']:10.1%} {(c['fix_ok']/nf if nf else float('nan')):15.1%} {c['nofix_ok']/(c['n']-nf):18.1%}")
json.dump(ex, open(f"{root}/results/analysis/leak_runs.json", "w"))
