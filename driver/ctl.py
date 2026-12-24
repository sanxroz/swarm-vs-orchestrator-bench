#!/usr/bin/env python3
"""Tiny admin client: ctl.py launch|runs|run|spend|stop ..."""
import json, os, sys, urllib.request as ur
root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
env = dict(l.rstrip("\n").split("=", 1) for l in open(f"{root}/.env") if "=" in l and not l.startswith("#"))
def api(path, body=None):
    req = ur.Request(env["BENCH_URL"] + path, json.dumps(body).encode() if body is not None else None,
                     {"Authorization": "Bearer " + env["BENCH_ADMIN_TOKEN"], "content-type": "application/json", "user-agent": "bench/1"})
    import time, urllib.error
    for k in range(6):
        try: return json.load(ur.urlopen(req, timeout=120))
        except urllib.error.HTTPError as e:
            if e.code < 500 and e.code != 429: raise
            err = e
        except Exception as e: err = e
        time.sleep(3 * (k + 1))
    raise err
if __name__ == "__main__":
    c = sys.argv[1]
    if c == "spend": print(json.dumps(api("/admin/spend"), indent=1))
    elif c == "runs": print(json.dumps(api("/admin/runs" + (f"?group={sys.argv[2]}" if len(sys.argv) > 2 else "")), indent=0))
    elif c == "run": print(json.dumps(api(f"/admin/run?id={sys.argv[2]}"), indent=1))
    elif c == "stop": print(api("/admin/stop", {"group": sys.argv[2]}))
    elif c == "launch": print(api("/admin/launch", json.loads(sys.argv[2])))
