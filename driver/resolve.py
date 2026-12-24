#!/usr/bin/env python3
"""Decide where each instance's image comes from.
ready.json   = instances whose image is already in the Cloudflare registry (listed live).
hubrefs.json = docker.io/<repo>@<digest> for everything else (Cloudflare runs public Docker Hub images directly; nothing is stored in our 50 GB registry)."""
import json, os, subprocess, sys, concurrent.futures as cf
root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OVERRIDE = {"astropy__astropy-13236": "swe-astropy-13236"}
def short(i): return OVERRIDE.get(i) or "swe-" + i.replace("__", "-").replace("_", "-").lower()
imgs = {x["instance_id"]: x["image"] for f in ("set1", "set2_candidates") for x in json.load(open(f"{root}/instances/{f}.json"))}
imgs["astropy__astropy-13236"] = "swebench/sweb.eval.x86_64.astropy_1776_astropy-13236:latest"
p = subprocess.run(["npx", "-y", "wrangler", "containers", "images", "list"], cwd=f"{root}/driver/worker", capture_output=True, text=True, timeout=300)
reg = {l.split()[0] for l in p.stdout.splitlines() if l.startswith("swe-")}
ready = sorted(i for i in imgs if short(i) in reg)
json.dump(ready, open(f"{root}/instances/ready.json", "w"), indent=1)
hp = f"{root}/instances/hubrefs.json"
hub = json.load(open(hp)) if os.path.exists(hp) else {}
def digest(i):
    img = imgs[i]
    p = subprocess.run(["skopeo", "inspect", "--override-os", "linux", "--override-arch", "amd64", "docker://" + img], capture_output=True, text=True)
    return i, "docker.io/" + img.split(":")[0] + "@" + json.loads(p.stdout)["Digest"] if p.returncode == 0 else None
todo = [i for i in imgs if i not in ready and i not in hub]
with cf.ThreadPoolExecutor(6) as ex:
    for i, ref in ex.map(digest, todo):
        if ref: hub[i] = ref
        else: print("no digest", i)
json.dump(hub, open(hp, "w"), indent=1)
print(len(ready), "in registry;", len([i for i in imgs if i not in ready and i in hub]), "via docker hub;", len(imgs), "total known")
