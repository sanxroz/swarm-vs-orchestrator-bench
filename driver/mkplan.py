#!/usr/bin/env python3
"""mkplan.py <out.json> <arms comma> <models comma> <instances file or 'ready:pilot'> [seed]"""
import json, sys, os
root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
out, arms, models, src = sys.argv[1:5]; seed = int(sys.argv[5]) if len(sys.argv) > 5 else 0
ready = set(json.load(open(f"{root}/instances/deployable.json")))
ids = json.load(open(f"{root}/instances/pilot_set1.json")) if src == "pilot" else json.load(open(f"{root}/instances/pilot_set2.json")) if src == "pilot2" else [x["instance_id"] for x in json.load(open(f"{root}/instances/{src}.json"))]
import random as _r
gate = {}
for l in open(f"{root}/results/gate.jsonl"): g = json.loads(l); gate[g["instance_id"]] = gate.get(g["instance_id"]) or g["resolved"]
ids = [i for i in ids if i in ready and i != "astropy__astropy-13236" and gate.get(i)]  # only instances whose gold patch resolves in our containers
_r.Random(7).shuffle(ids)
cfg = {"effort": "medium", "token_cap": 1_000_000, "wall_s": 1500, "max_turns": 100}
M = {"luna": "openai/gpt-6-luna", "haiku": "anthropic/claude-haiku-5-5", "sonnet": "anthropic/claude-sonnet-5-5", "dsv4": "cf/@cf/deepseek-ai/deepseek-v4.1-flash-1214", "glm": "cf/@cf/zai-org/glm-5.3", "qwen": "cf/@cf/qwen/qwen3.8-27b"}
plan = []
for i in ids:
    for a in arms.split(","):
        if a == "B2":  # strong lead + cheap workers: the only mixed-model arm
            plan.append({"instance": i, "arm": a, "model": M["glm"], "worker_model": M["luna"], "seed": seed, "config": dict(cfg)}); continue
        for m in models.split(","):
            plan.append({"instance": i, "arm": a, "model": M[m], "seed": seed, "config": dict(cfg)})
json.dump(plan, open(out, "w"), indent=1); print(len(plan), "jobs")
