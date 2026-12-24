#!/usr/bin/env python3
"""Gold-patch gate: the gold patch must resolve in our container. Usage: gate.py [instance ...] (default: all ready). Appends to results/gate.jsonl."""
import json, os, sys, concurrent.futures as cf
sys.path.insert(0, os.path.dirname(__file__))
from ctl import api, root
import run
from score import grade
ids = sys.argv[1:] or json.load(open(f"{root}/instances/deployable.json"))
fp = f"{root}/results/gate.jsonl"
done = {json.loads(l)["instance_id"] for l in open(fp) if json.loads(l).get("resolved")} if os.path.exists(fp) else set()
todo = [i for i in ids if i not in done]
def one(i):
    meta = json.load(open(f"{root}/instances/meta/{i}.json"))
    r = run.launch_wait({"run_id": f"gate.{i}", "group_id": "gate", "instance_id": i, "arm": "gate", "role": "eval", "mode": "eval", "model": "none", "budget": 0.01,
                         "config": {"patch": meta["patch"], "eval_timeout": 1500}})
    g = grade(r) if r else {"resolved": False, "reason": "no run"}
    g["instance_id"] = i
    open(fp, "a").write(json.dumps(g) + "\n")
    return g
with cf.ThreadPoolExecutor(8) as ex:
    for g in ex.map(one, todo): print(g["instance_id"], g.get("resolved"), g.get("reason") or g.get("applied"), flush=True)
