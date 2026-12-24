#!/usr/bin/env python3
"""Export every trajectory of valid jobs to results/traj/<exp>.jsonl.gz (one line per agent run: {run_id, job, arm, model, events})."""
import gzip, json, os, sys, base64
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(__file__))
from ctl import api
root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
os.makedirs(f"{root}/results/traj", exist_ok=True)
def one(item):
    r, rid = item
    try:
        rows = api("/admin/traj?id=" + rid)
        ev = json.loads(gzip.decompress(base64.b64decode("".join(x["body"] for x in rows)))) if rows else []
    except Exception as e:
        ev = [{"kind": "export_error", "r": str(e)[:100]}]
    return {"run_id": rid, "job": r["job"], "arm": r["arm"], "model": r["model"], "events": ev}
for e in sys.argv[1:]:
    rows = [json.loads(l) for l in open(f"{root}/results/{e}.jsonl")]
    items = [(r, rid) for r in rows if not r.get("invalid") for rid in [a["run_id"] for a in r["agents"]] + [w for a in r["agents"] for w in (a.get("spawned") or [])]]
    with ThreadPoolExecutor(12) as ex, gzip.open(f"{root}/results/traj/{e}.jsonl.gz", "wt") as out:
        for o in ex.map(one, items): out.write(json.dumps(o) + "\n")
    print(e, len(items), os.path.getsize(f"{root}/results/traj/{e}.jsonl.gz") // 1000000, "MB", flush=True)
