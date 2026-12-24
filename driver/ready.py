#!/usr/bin/env python3
"""Write instances/ready.json from the copy log (instances whose image is in the Cloudflare registry) plus the smoke instance."""
import json, os
root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
ok = {"astropy__astropy-13236"}
import glob
for l in (x for f in glob.glob(f"{root}/instances/copy*.log") for x in open(f)):
    p = l.split()
    if len(p) >= 2 and p[1] in ("copied", "exists"): ok.add(p[0])
json.dump(sorted(ok), open(f"{root}/instances/ready.json", "w"), indent=1)
print(len(ok), "ready")
