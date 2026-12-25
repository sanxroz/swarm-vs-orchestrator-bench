#!/usr/bin/env python3
"""Why runs fail: compare each agent patch with the gold patch, and tie behavior to outcome. Usage: why.py exp ..."""
import gzip, json, os, re, sys, collections, statistics as st
root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
def files(p): return set(re.findall(r"^diff --git a/(\S+)", p, re.M))
def changed(p): return {l for l in p.splitlines() if (l.startswith(("+", "-"))) and not l.startswith(("+++", "---")) and l[1:].strip()}
def jac(a, b): return len(a & b) / len(a | b) if (a | b) else 0.0
TEST = re.compile(r"pytest|runtests|tox\b|unittest|manage\.py test|bin/test|nosetests|make test")
EDITISH = re.compile(r"sed -i|git apply|<<\s*['\"]?\w+|\bopen\([^)]*['\"]w|write_text|perl -pi")
meta = {}
def gold(i):
    if i not in meta: meta[i] = json.load(open(f"{root}/instances/meta/{i}.json")) if os.path.exists(f"{root}/instances/meta/{i}.json") else None
    return meta[i]
rowsby = {}
for e in sys.argv[1:]:
    for l in open(f"{root}/results/{e}.jsonl"):
        r = json.loads(l)
        if not r.get("invalid"): rowsby[r["job"]] = r
S2 = {x["instance_id"]: x for x in json.load(open(f"{root}/instances/set2_candidates.json"))}
def goldpatch(i):
    g = gold(i)
    if g: return g["patch"]
    return S2.get(i, {}).get("patch", "")
out = []
for e in sys.argv[1:]:
    for l in gzip.open(f"{root}/results/traj/{e}.jsonl.gz", "rt"):
        t = json.loads(l)
        job = t["job"]; r = rowsby.get(job)
        if not r: continue
        idx = [a["run_id"] for a in r["agents"]].index(t["run_id"]) if t["run_id"] in [a["run_id"] for a in r["agents"]] else None
        if idx is None: continue
        a = r["agents"][idx]
        pf = f"{root}/results/patches/{job}.json"
        if not os.path.exists(pf): continue
        ps = json.load(open(pf)); p = ps[idx] if idx < len(ps) else ""
        gp = goldpatch(r["instance"])
        if not gp: continue
        gf, pf_ = files(gp), files(p)
        cat = "empty" if not p else "same files" if pf_ == gf else "superset" if pf_ > gf else "subset" if pf_ < gf and pf_ else "overlap" if pf_ & gf else "disjoint"
        calls = [(ev["t"], c) for ev in t["events"] if ev["kind"] == "assistant" for c in ev.get("calls") or []]
        bash = [(tm, c["a"]) for tm, c in calls if c["n"] == "bash"]
        edit_t = [tm for tm, c in calls if c["n"] in ("edit_file", "write_file")] + [tm for tm, cmd in bash if EDITISH.search(cmd) and not TEST.search(cmd)]
        test_t = [tm for tm, cmd in bash if TEST.search(cmd)]
        fe = min(edit_t) if edit_t else None
        n_mod = sum(1 for tm, c in calls if c["n"] == "bash" and re.search(r"python3?\s+(-\s*<<|-c|\S+\.py)", c["a"]) and not TEST.search(c["a"]))
        summ = next((c["a"] for tm, c in calls if c["n"] == "submit"), "")
        out.append(dict(model=t["model"].split("/")[-1][:12], arm=t["arm"], ok=bool(a["eval"].get("resolved")), cat=cat, jac=jac(changed(p), changed(gp)), size_ratio=len(changed(p)) / max(1, len(changed(gp))),
                        tests_after=any(x > fe for x in test_t) if fe is not None else False, tests=len(test_t), ran_py=n_mod, turns=sum(1 for ev in t["events"] if ev["kind"] == "assistant"),
                        stop=a.get("stop"), claims_pass=bool(re.search(r"pass|verified|all tests|no regress", summ, re.I)), instance=r["instance"]))
json.dump(out, open(f"{root}/results/analysis/why_features.json", "w"))
print(f"n agent runs: {len(out)}")
def m(x): x = list(x); return sum(x) / len(x) if x else float("nan")
print("\n== patch vs gold patch, by model and outcome (share of runs)")
g = collections.defaultdict(list)
for o in out: g[(o["model"], o["ok"])].append(o)
cats = ["same files", "superset", "subset", "overlap", "disjoint", "empty"]
print(f"{'model':12s} {'ok':2s} {'n':>5s} " + " ".join(f"{c:>10s}" for c in cats) + "  jaccard  size×gold")
for k, v in sorted(g.items()):
    print(f"{k[0]:12s} {'Y' if k[1] else 'N':2s} {len(v):5d} " + " ".join(f"{m(o['cat']==c for o in v):10.1%}" for c in cats) + f"  {m(o['jac'] for o in v):6.2f}  {st.median(o['size_ratio'] for o in v):6.2f}")
print("\n== verification behavior by outcome")
print(f"{'model':12s} {'ok':2s} {'n':>5s} {'tests_after_edit':>16s} {'#tests':>7s} {'#python_scripts':>15s} {'claims_pass':>11s} {'turns':>6s}")
for k, v in sorted(g.items()):
    print(f"{k[0]:12s} {'Y' if k[1] else 'N':2s} {len(v):5d} {m(o['tests_after'] for o in v):16.1%} {m(o['tests'] for o in v):7.1f} {m(o['ran_py'] for o in v):15.1f} {m(o['claims_pass'] for o in v):11.1%} {m(o['turns'] for o in v):6.1f}")
print("\n== resolve rate conditioned on running tests after the first edit (arms A, A4 only)")
for mod in sorted({o['model'] for o in out}):
    for flag in (True, False):
        v = [o for o in out if o['model'] == mod and o['arm'] in ('A', 'A4') and o['tests_after'] == flag]
        if v: print(f"{mod:12s} tests_after_edit={flag!s:5s} n={len(v):4d} resolved={m(o['ok'] for o in v):.1%}")
