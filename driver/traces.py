#!/usr/bin/env python3
"""Behavior features from exported trajectories, joined to outcomes. Usage: traces.py exp ..."""
import gzip, json, os, re, sys, collections, statistics as st
root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
EDIT = re.compile(r"sed -i|cat\s*>|>>|tee |git apply|patch -p|\.write_text|open\([^)]*['\"]w|write\(|perl -pi|git checkout -- |str\.replace|\.replace\(")
TEST = re.compile(r"pytest|runtests|tox|unittest|manage\.py test|bin/test|python -m (?:pytest|unittest)|nosetests|make test")
res = {}
for e in sys.argv[1:]:
    for l in open(f"{root}/results/{e}.jsonl"):
        r = json.loads(l)
        if r.get("invalid"): continue
        for a in r["agents"]:
            res[a["run_id"]] = (r, a, bool(a["eval"].get("resolved")))
feat = []
for e in sys.argv[1:]:
    for l in gzip.open(f"{root}/results/traj/{e}.jsonl.gz", "rt"):
        t = json.loads(l)
        if t["run_id"] not in res: continue  # workers: not scored
        r, a, ok = res[t["run_id"]]
        calls = [(ev["t"], c) for ev in t["events"] if ev["kind"] == "assistant" for c in ev.get("calls") or []]
        n = collections.Counter(c["n"] for _, c in calls)
        bash = [(tm, c["a"]) for tm, c in calls if c["n"] == "bash"]
        tests = [tm for tm, cmd in bash if TEST.search(cmd)]
        edits = [tm for tm, c in calls if c["n"] in ("edit_file", "write_file")] + [tm for tm, cmd in bash if EDIT.search(cmd) and not TEST.search(cmd)]
        turns = sum(1 for ev in t["events"] if ev["kind"] == "assistant")
        total = max([ev["t"] for ev in t["events"]] or [0])
        feat.append(dict(model=t["model"].split("/")[-1][:14], arm=t["arm"], ok=ok, turns=turns, secs=total, tests=len(tests), edits=len(edits),
                         first_edit=min(edits) / total if edits and total else None, test_after_edit=any(x > min(edits) for x in tests) if edits else False,
                         no_edit=not edits, reads=n["read_file"], bash=n["bash"], spawn=n["spawn_worker"], posts=n["board_post"]))
def m(xs): xs = [x for x in xs if x is not None]; return st.mean(xs) if xs else float("nan")
print(f"{'model':14s} {'arm':3s} {'ok':>3s} {'n':>5s} {'turns':>6s} {'secs':>6s} {'tests':>6s} {'edits':>6s} {'noedit':>7s} {'test_after_edit':>15s} {'first_edit@':>11s}")
g = collections.defaultdict(list)
for f in feat: g[(f["model"], f["arm"], f["ok"])].append(f)
for k, v in sorted(g.items()):
    print(f"{k[0]:14s} {k[1]:3s} {'Y' if k[2] else 'N':>3s} {len(v):5d} {m(x['turns'] for x in v):6.1f} {m(x['secs'] for x in v):6.0f} {m(x['tests'] for x in v):6.1f} {m(x['edits'] for x in v):6.1f} {m(x['no_edit'] for x in v):7.1%} {m(x['test_after_edit'] for x in v):15.1%} {m(x['first_edit'] for x in v):11.2f}")
