#!/usr/bin/env python3
"""Mark jobs in results/<exp>.jsonl whose agents ended on an API error as invalid (kept for audit, excluded from analysis, re-run on resume)."""
import json, os, sys
root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
for e in sys.argv[1:]:
    fp = f"{root}/results/{e}.jsonl"
    if not os.path.exists(fp): continue
    out, n = [], 0
    for l in open(fp):
        r = json.loads(l)
        if not r.get("invalid") and any(str(a.get("stop")).startswith("api_error") for a in r["agents"]):
            r["invalid"] = True; r["invalid_reason"] = "api_error"; n += 1
        out.append(json.dumps(r))
    open(fp, "w").write("\n".join(out) + "\n"); print(e, "marked", n)
