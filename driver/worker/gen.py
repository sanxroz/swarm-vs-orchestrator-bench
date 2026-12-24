#!/usr/bin/env python3
"""Generate src/classes.js and wrangler.jsonc from instances/selected.json (list of {instance_id}).
Each SWE-bench instance image needs its own container class (image is fixed per class)."""
import json, os, sys
root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
acct = [l.split("=",1)[1].strip() for l in open(f"{root}/.env") if l.startswith("CLOUDFLARE_ACCOUNT_ID=")][0]
sel = json.load(open(f"{root}/instances/selected.json"))
d1 = json.load(open(f"{root}/driver/worker/d1.json"))["database_id"]
tag = os.environ.get("IMAGE_TAG", "v1")
OVERRIDE = {"astropy__astropy-13236": "swe-astropy-13236"}
def short(i): return OVERRIDE.get(i) or "swe-" + i.replace("__", "-").replace("_", "-").lower()
classes, cont = [], []
used = {r["cls"] for r in sel if r.get("cls")}
nxt = max([int(c[1:]) for c in used] + [-1]) + 1
for r in sel:
    if not r.get("cls"):
        r["cls"] = f"C{nxt}"; nxt += 1
ready_f = f"{root}/instances/ready.json"
reg = set(json.load(open(ready_f))) if os.path.exists(ready_f) else set()      # image already in the Cloudflare registry
hubf = f"{root}/instances/hubrefs.json"
hub = json.load(open(hubf)) if os.path.exists(hubf) else {}                  # else: public Docker Hub image pinned by digest
ready = reg | set(hub)
json.dump(sel, open(f"{root}/instances/selected.json", "w"), indent=2)  # persist class numbers for every instance
sel = [r for r in sel if r["instance_id"] in ready]  # only instances whose image is in the registry go into the deploy
for r in sel:
    c = r["cls"]
    classes.append(f"export class {c} extends Base {{}}")
    cont.append({"class_name": c, "image": (f"registry.cloudflare.com/{acct}/{short(r['instance_id'])}:{tag}" if r["instance_id"] in reg else hub[r["instance_id"]]), "instance_type": "standard-3", "max_instances": 8})
open(f"{root}/driver/worker/src/classes.js", "w").write('import { Base } from "./base.js";\n' + "\n".join(classes) + "\n")
# durable-object migrations are append-only: classes already migrated keep their tag, new ones get a new tag
mf = f"{root}/driver/worker/migrations.json"
migs = json.load(open(mf)) if os.path.exists(mf) else []
have = {c for m in migs for c in m["new_sqlite_classes"]}
new = [r["cls"] for r in sel if r["cls"] not in have]
if new: migs.append({"tag": f"v{len(migs) + 1}", "new_sqlite_classes": new})
json.dump(migs, open(mf, "w"), indent=1)
cfg = {"name": "swarm-bench", "main": "src/index.js", "compatibility_date": "2026-12-01", "compatibility_flags": ["nodejs_compat"],
  "rules": [{"type": "Text", "globs": ["**/*.py"], "fallthrough": True}],
  "ai": {"binding": "AI"}, "d1_databases": [{"binding": "DB", "database_name": "swarm-bench", "database_id": d1}],
  "containers": cont,
  "durable_objects": {"bindings": [{"name": r["cls"], "class_name": r["cls"]} for r in sel]},
  "migrations": migs}
json.dump(cfg, open(f"{root}/driver/worker/wrangler.jsonc", "w"), indent=2)
print(len(sel), "classes")
