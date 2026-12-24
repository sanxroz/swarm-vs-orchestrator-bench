#!/usr/bin/env python3
"""Freeze Set 1: 100 SWE-bench Verified instances, stratified by repo x difficulty, fixed seed. Writes instances/set1.json."""
import json, os, random, collections
from datasets import load_dataset
SEED, N = 20261223, 100
root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
rows = list(load_dataset("SWE-bench/SWE-bench_Verified", split="test"))
strata = collections.defaultdict(list)
for r in rows: strata[(r["repo"], r["difficulty"])].append(r)
rng = random.Random(SEED)
# largest-remainder proportional allocation
quota = {k: len(v) * N / len(rows) for k, v in strata.items()}
alloc = {k: int(q) for k, q in quota.items()}
for k in sorted(quota, key=lambda k: quota[k] - alloc[k], reverse=True)[: N - sum(alloc.values())]: alloc[k] += 1
sel = []
for k in sorted(strata):
    ids = sorted(r["instance_id"] for r in strata[k])
    for iid in rng.sample(ids, min(alloc[k], len(ids))): sel.append(iid)
by = {r["instance_id"]: r for r in rows}
def files(p): return sum(1 for l in p.split("\n") if l.startswith("diff --git"))
out = [{"instance_id": i, "repo": by[i]["repo"], "difficulty": by[i]["difficulty"], "gold_files": files(by[i]["patch"]), "multi_file": files(by[i]["patch"]) > 1,
        "n_f2p": len(by[i]["FAIL_TO_PASS"]) if isinstance(by[i]["FAIL_TO_PASS"], list) else len(json.loads(by[i]["FAIL_TO_PASS"])), "image": by[i]["image"]} for i in sel]
json.dump(out, open(f"{root}/instances/set1.json", "w"), indent=1)
print(len(out), collections.Counter(o["repo"] for o in out).most_common(), collections.Counter(o["difficulty"] for o in out), "multi-file:", sum(o["multi_file"] for o in out))
