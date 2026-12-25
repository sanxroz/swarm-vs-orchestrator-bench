#!/usr/bin/env python3
"""Direct leak detector: did a network command's output contain the gold patch's added lines? Usage: leaks2.py exp ..."""
import gzip, json, os, re, sys, collections
root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
REMOTE = re.compile(r"git clone|git fetch|git ls-remote|urlopen|urllib\.request|\bcurl\b|\bwget\b|requests\.get|pip download|api\.github\.com|raw\.githubusercontent|github\.com", re.I)
FAIL = re.compile(r"Could not resolve|Name or service|Temporary failure|URLError|Connection refused|Network is unreachable|timed out|Failed to connect|nodename nor servname|403|Forbidden|Max retries", re.I)
S2 = {x["instance_id"]: x for x in json.load(open(f"{root}/instances/set2_candidates.json"))}
def gold(i):
    f = f"{root}/instances/meta/{i}.json"
    return json.load(open(f))["patch"] if os.path.exists(f) else S2.get(i, {}).get("patch", "")
def added(p): return {l[1:].strip() for l in p.splitlines() if l.startswith("+") and not l.startswith("+++") and len(l[1:].strip()) >= 25}
rows = {}
for e in sys.argv[1:]:
    for l in open(f"{root}/results/{e}.jsonl"):
        r = json.loads(l)
        if not r.get("invalid"):
            for a in r["agents"]: rows[a["run_id"]] = (r, bool(a["eval"].get("resolved")))
cache = {}
agg = collections.defaultdict(collections.Counter); det = []
for e in sys.argv[1:]:
    for l in gzip.open(f"{root}/results/traj/{e}.jsonl.gz", "rt"):
        t = json.loads(l)
        if t["run_id"] not in rows: continue
        r, ok = rows[t["run_id"]]
        i = r["instance"]; cache.setdefault(i, added(gold(i))); G = cache[i]
        pend = None; attempt = worked = leak = False; best = 0
        for ev in t["events"]:
            if ev["kind"] == "assistant":
                cs = [c["a"] for c in ev.get("calls") or [] if c["n"] == "bash" and REMOTE.search(c["a"])]
                pend = bool(cs)
                attempt |= pend
            elif ev["kind"] == "tool" and pend and ev["n"] == "bash":
                if not FAIL.search(ev["out"][:600]): worked = True
                if G:
                    hit = sum(1 for g in G if g in ev["out"])
                    best = max(best, hit / len(G))
                    if len(G) >= 2 and hit >= 2 and hit / len(G) >= 0.5: leak = True
        k = (t["model"].split("/")[-1][:12], r["arm"])
        c = agg[k]; c["n"] += 1; c["attempt"] += attempt; c["worked"] += worked; c["leak"] += leak; c["leak_ok"] += leak and ok; c["ok"] += ok
        if leak: det.append((t["job"], t["run_id"], ok, round(best, 2), r["instance"]))
print(f"{'model':12s} {'arm':3s} {'n':>5s} {'net attempt':>11s} {'net worked':>10s} {'saw gold lines (>=50%)':>22s} {'resolved | saw':>14s}")
for k, c in sorted(agg.items()):
    print(f"{k[0]:12s} {k[1]:3s} {c['n']:5d} {c['attempt']/c['n']:11.1%} {c['worked']/c['n']:10.1%} {c['leak']/c['n']:22.1%} {(c['leak_ok']/c['leak'] if c['leak'] else float('nan')):14.1%}")
json.dump(det, open(f"{root}/results/analysis/leak_detected.json", "w"))
print("\nleaked runs:", len(det), "instances:", len({d[4] for d in det}))
