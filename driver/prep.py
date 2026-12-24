#!/usr/bin/env python3
"""Load SWE-bench Verified rows for instances/selected.json, build eval scripts with the swebench library, upload to the Worker.
Usage: .venv/bin/python driver/prep.py"""
import json, os, sys, urllib.request as ur
from datasets import load_dataset
from swebench.harness.utils import make_test_spec
root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
env = dict(l.rstrip("\n").split("=", 1) for l in open(f"{root}/.env") if "=" in l and not l.startswith("#"))
sel = json.load(open(f"{root}/instances/selected.json"))
ds = {r["instance_id"]: r for r in load_dataset("SWE-bench/SWE-bench_Verified", split="test")}
rows = []
os.makedirs(f"{root}/instances/meta", exist_ok=True)
for s in sel:
    mp = f"{root}/instances/meta/{s['instance_id']}.json"
    if os.path.exists(mp) and json.load(open(mp)).get("set") == 2:
        m = json.load(open(mp))
        rows.append({"instance_id": m["instance_id"], "cls": s["cls"], "problem_statement": m["problem_statement"], "repo_dir": "/testbed", "base_commit": m["base_commit"], "eval_script": m["eval_script"]})
        continue
    r = ds[s["instance_id"]]
    spec = make_test_spec(dict(r))
    row = {"instance_id": r["instance_id"], "cls": s["cls"], "problem_statement": r["problem_statement"], "repo_dir": "/testbed",
           "base_commit": r["base_commit"], "eval_script": spec.eval_script}
    rows.append(row)
    json.dump({k: r[k] for k in ("instance_id", "repo", "version", "FAIL_TO_PASS", "PASS_TO_PASS", "patch", "difficulty", "image")}, open(f"{root}/instances/meta/{r['instance_id']}.json", "w"))
for i in range(0, len(rows), 20):
    req = ur.Request(env["BENCH_URL"] + "/admin/instances", json.dumps(rows[i:i + 20]).encode(), {"Authorization": "Bearer " + env["BENCH_ADMIN_TOKEN"], "content-type": "application/json", "user-agent": "bench/1"})
    print(ur.urlopen(req).read().decode())
