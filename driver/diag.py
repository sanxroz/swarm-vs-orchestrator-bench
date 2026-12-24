#!/usr/bin/env python3
"""Mechanism diagnostics: tokens, stop reasons, delegation and board use. Usage: diag.py <exp> ..."""
import json, os, sys, collections, statistics as st
root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
rows = []
for e in sys.argv[1:]:
    fp = f"{root}/results/{e}.jsonl"
    if os.path.exists(fp): rows += [r for r in map(json.loads, open(fp)) if not r.get("invalid")]
by = collections.defaultdict(list)
for r in rows: by[(r["model"].split("/")[-1][:22], r["arm"])].append(r)
print(f"{'model':22s} {'arm':3s} {'n':>4s} {'tok/job(k)':>10s} {'turns/agent':>11s} {'stop!=submit':>12s} {'workers/job':>11s} {'posts/peer':>10s}")
for (m, a), rs in sorted(by.items()):
    ag = [x for r in rs for x in r["agents"]]
    tok = [sum(((x.get("usage") or {}).get("prompt", 0) + (x.get("usage") or {}).get("completion", 0)) for x in r["agents"]) for r in rs]
    turns = [(x.get("usage") or {}).get("calls", 0) for x in ag]
    bad = sum(1 for x in ag if x.get("stop") != "submitted") / max(1, len(ag))
    wk = st.mean(len(r["agents"][0].get("spawned") or []) for r in rs) if a in ("B", "B2", "BF") else float("nan")
    po = st.mean((x.get("usage") or {}).get("posts", 0) for x in ag) if a == "C" else float("nan")
    print(f"{m:22s} {a:3s} {len(rs):4d} {st.mean(tok) / 1000:10.0f} {st.mean(turns):11.1f} {bad:12.1%} {wk:11.2f} {po:10.2f}")
stops = collections.Counter((r["arm"], x.get("stop")) for r in rows for x in r["agents"] if x.get("stop") != "submitted")
print("non-submit stops:", dict(stops))
