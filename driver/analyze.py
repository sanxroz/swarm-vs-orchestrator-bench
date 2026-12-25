#!/usr/bin/env python3
"""Summarize results/*.jsonl. Usage: analyze.py <experiment> [<experiment> ...]
Per (model, arm): n, per-agent resolve rate, selected-patch rate (C/D), cost per job, cost per resolved task, p50/p95 wall, silent peers.
Paired comparisons against arm A (same model, same instances): difference with 95% bootstrap interval and exact McNemar p."""
import json, os, sys, random, math, statistics as st, collections
root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
args = [a for a in sys.argv[1:] if not a.startswith("--")]
opt = {a.split("=")[0]: a.split("=")[1] for a in sys.argv[1:] if a.startswith("--") and "=" in a}  # --set=1|2  --files=single|multi
S1 = {x["instance_id"]: x for x in json.load(open(f"{root}/instances/set1.json"))}
S2 = {x["instance_id"]: x for x in json.load(open(f"{root}/instances/set2_candidates.json"))}


LEAKED = {d[4] for d in json.load(open(f"{root}/results/analysis/leak_detected.json"))} if opt.get("--exclude-leaked") == "1" else set()


def keep(r):
    i = r["instance"]
    if i in LEAKED: return False
    if opt.get("--set") == "1" and i not in S1: return False
    if opt.get("--set") == "2" and i not in S2: return False
    meta = S1.get(i) or S2.get(i) or {}
    if opt.get("--files") == "multi" and not (meta.get("gold_files", 1) > 1): return False
    if opt.get("--files") == "single" and meta.get("gold_files", 1) > 1: return False
    return True


rows = []
for e in args:
    fp = f"{root}/results/{e}.jsonl"
    if os.path.exists(fp): rows += [r for r in map(json.loads, open(fp)) if not r.get("invalid") and keep(r)]


def agent_rate(r):  # mean resolved over the agents of one job
    ag = r["agents"]
    return sum(bool(a["eval"].get("resolved")) for a in ag) / max(1, len(ag))


def pct(x, q):
    x = sorted(x)
    return x[min(len(x) - 1, int(q * len(x)))] if x else float("nan")


def bootstrap(diffs, n=10000, seed=1):
    rng = random.Random(seed); m = len(diffs)
    means = sorted(sum(rng.choice(diffs) for _ in range(m)) / m for _ in range(n))
    return means[int(.025 * n)], means[int(.975 * n)]


def mcnemar(b, c):  # exact two-sided on discordant pairs
    n = b + c
    if n == 0: return 1.0
    k = min(b, c)
    p = sum(math.comb(n, i) for i in range(0, k + 1)) / 2 ** n
    return min(1.0, 2 * p)


def changed(patch):
    return {l.strip() for l in (patch or "").split("\n") if l[:1] in "+-" and not l.startswith(("+++", "---")) and l[1:].strip()}


def selected_resolved(r):
    """Agreement rule: patch most similar (Jaccard of changed lines) to the others; ties: smaller patch, then lowest index."""
    ps = json.load(open(f"{root}/results/patches/{r['job']}.json"))
    cs = [changed(p) for p in ps]
    def jac(a, b): return len(a & b) / len(a | b) if (a | b) else 1.0
    score = [sum(jac(cs[i], cs[j]) for j in range(len(cs)) if j != i) for i in range(len(cs))]
    best = max(range(len(cs)), key=lambda i: (round(score[i], 9), -len(cs[i]), -i))
    return bool(r["agents"][best]["eval"].get("resolved"))


by = collections.defaultdict(dict)  # (model, arm) -> {(instance, seed): row}
for r in rows: by[(r["model"], r["arm"])][(r["instance"], r["seed"])] = r
print(f"{'model':34s} {'arm':3s} {'n':>3s} {'resolved':>8s} {'$/job':>8s} {'$/resolved':>10s} {'p50s':>6s} {'p95s':>6s}")
for (m, a), d in sorted(by.items()):
    rs = list(d.values()); n = len(rs)
    rate = sum(agent_rate(r) for r in rs) / n
    cost = sum(r["cost_usd"] for r in rs)
    solved = sum(agent_rate(r) for r in rs)
    walls = [x["wall_s"] for r in rs for x in r["agents"] if x.get("wall_s")]
    print(f"{m:34s} {a:3s} {n:3d} {rate:8.1%} {cost / n:8.4f} {(cost / solved if solved else float('nan')):10.4f} {pct(walls, .5):6.0f} {pct(walls, .95):6.0f}")
print()
for (m, a), d in sorted(by.items()):
    if a in ("C", "D") and d:
        rs = list(d.values())
        print(f"{m} {a}: selected patch {sum(selected_resolved(r) for r in rs) / len(rs):.1%}, best-of-4 upper bound {sum(any(x['eval'].get('resolved') for x in r['agents']) for r in rs) / len(rs):.1%}, "
              + (f", silent peers (never posted) {sum(1 for r in rs for x in r['agents'] if not (x.get('usage') or {}).get('posts', 0)) / (4 * len(rs)):.0%}" if a == "C" else ""))
print()
def inst_mean(d):  # instance -> mean resolve rate over seeds (cluster = instance)
    acc = collections.defaultdict(list)
    for (i, sd), r in d.items(): acc[i].append(agent_rate(r))
    return {i: sum(v) / len(v) for i, v in acc.items()}
def cost_of(d): return sum(r["cost_usd"] for r in d.values()) / max(1, len(d))
for (m, a), d in sorted(by.items()):
    if a == "A": continue
    base = by.get((m, "A"), {})
    x, y = inst_mean(d), inst_mean(base)
    keys = sorted(set(x) & set(y))
    if not keys: continue
    diffs = [x[k] - y[k] for k in keys]
    lo, hi = bootstrap(diffs)
    b = sum(1 for v in diffs if v > 1e-9); c = sum(1 for v in diffs if v < -1e-9)
    cb = cost_of({k: base[k] for k in base if k[0] in keys}); ca = cost_of({k: d[k] for k in d if k[0] in keys})
    print(f"{m} {a} vs A: n={len(keys)} diff={sum(diffs) / len(keys):+.1%} 95%CI [{lo:+.1%}, {hi:+.1%}] better={b} worse={c} sign-test p={mcnemar(b, c):.3f}  cost x{(ca / cb if cb else float('nan')):.1f}")
