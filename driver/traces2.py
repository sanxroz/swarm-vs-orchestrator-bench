#!/usr/bin/env python3
"""Failure taxonomy, within-team diversity and patch convergence, lead delegation and board content. Usage: traces2.py exp ..."""
import gzip, json, os, re, sys, collections, statistics as st
root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
def changed(p): return {l for l in p.splitlines() if (l.startswith("+") or l.startswith("-")) and not l.startswith(("+++", "---"))}
def jac(a, b): return len(a & b) / len(a | b) if (a | b) else 1.0
rows = []
for e in sys.argv[1:]:
    rows += [r for r in map(json.loads, open(f"{root}/results/{e}.jsonl")) if not r.get("invalid")]
M = lambda r: r["model"].split("/")[-1][:14]
print("== failure taxonomy per agent (share of runs)")
tax = collections.defaultdict(collections.Counter)
for r in rows:
    for a in r["agents"]:
        ev = a["eval"] if isinstance(a["eval"], dict) else {}
        rep = ev.get("report", {})
        k = "resolved" if ev.get("resolved") else "empty patch" if not a.get("patch_len") else "patch did not apply" if not rep.get("patch_successfully_applied") else "applied, tests fail"
        tax[(M(r), r["arm"])][k] += 1
        tax[(M(r), r["arm"])]["_n"] += 1
for k, c in sorted(tax.items()):
    n = c["_n"]; print(f"{k[0]:14s} {k[1]:3s} n={n:5d} " + "  ".join(f"{x}={c[x]/n:.1%}" for x in ("resolved", "applied, tests fail", "empty patch", "patch did not apply")))
print("\n== team diversity (C and D): per task, 4 agents' outcomes")
div = collections.defaultdict(collections.Counter)
for r in rows:
    if r["arm"] in ("C", "D") and len(r["agents"]) == 4:
        s = sum(bool(a["eval"].get("resolved")) for a in r["agents"])
        div[(M(r), r["arm"])]["all4" if s == 4 else "none" if s == 0 else "mixed"] += 1
for k, c in sorted(div.items()):
    n = sum(c.values()); print(f"{k[0]:14s} {k[1]:3s} tasks={n:4d} all-4-solve={c['all4']/n:.1%} mixed={c['mixed']/n:.1%} none={c['none']/n:.1%}")
print("\n== patch convergence: mean pairwise Jaccard of changed lines among the 4 agents (non-empty patches)")
conv = collections.defaultdict(list)
for r in rows:
    if r["arm"] in ("C", "D"):
        pf = f"{root}/results/patches/{r['job']}.json"
        if not os.path.exists(pf): continue
        ps = [changed(p) for p in json.load(open(pf)) if p]
        if len(ps) >= 2: conv[(M(r), r["arm"])].append(st.mean(jac(ps[i], ps[j]) for i in range(len(ps)) for j in range(i + 1, len(ps))))
for k, v in sorted(conv.items()): print(f"{k[0]:14s} {k[1]:3s} n={len(v):4d} mean jaccard={st.mean(v):.3f}")
print("\n== orchestrator: delegation (B arm)")
for e in sys.argv[1:]:
    fp = f"{root}/results/traj/{e}.jsonl.gz"
    if not os.path.exists(fp): continue
    lead = collections.defaultdict(list)
    for l in gzip.open(fp, "rt"):
        t = json.loads(l)
        if t["arm"] != "B" or "~" in t["run_id"].split(".")[-1] and ".w" in t["run_id"]: continue
        if re.search(r"\.w[0-9a-f]{6}$", t["run_id"]): continue
        calls = [c for ev in t["events"] if ev["kind"] == "assistant" for c in ev.get("calls") or []]
        sp = [c for c in calls if c["n"] == "spawn_worker"]
        lead[t["model"].split("/")[-1][:14]].append((len(sp), st.mean([len(c["a"]) for c in sp]) if sp else 0, sum(1 for c in calls if c["n"] == "apply_worker_patch"), sum(1 for c in calls if c["n"] in ("edit_file", "write_file")), len(calls)))
    for m, v in lead.items():
        print(f"{e:6s} {m:14s} leads={len(v):4d} spawns/lead={st.mean(x[0] for x in v):.2f} task-text chars={st.mean(x[1] for x in v):.0f} apply_worker_patch/lead={st.mean(x[2] for x in v):.2f} lead own edit-tool calls={st.mean(x[3] for x in v):.2f} calls/lead={st.mean(x[4] for x in v):.1f}")
print("\n== swarm board content (C arm)")
for e in sys.argv[1:]:
    fp = f"{root}/results/traj/{e}.jsonl.gz"
    if not os.path.exists(fp): continue
    posts = collections.defaultdict(list)
    for l in gzip.open(fp, "rt"):
        t = json.loads(l)
        if t["arm"] != "C": continue
        for ev in t["events"]:
            if ev["kind"] == "assistant":
                for c in ev.get("calls") or []:
                    if c["n"] == "board_post": posts[t["model"].split("/")[-1][:14]].append(c["a"])
    for m, v in posts.items():
        kw = {"claim/plan": r"\b(I will|I'll|plan|investigat|looking|will )", "root cause": r"root cause|cause", "patched/done": r"patch|fix(ed)?|applied|done|implemented", "tests": r"test|pytest", "warn/avoid": r"avoid|don't|do not|careful|beware|conflict"}
        print(f"{e:6s} {m:14s} posts={len(v)} mean chars={st.mean(len(x) for x in v):.0f} " + " ".join(f"{k}={sum(bool(re.search(p, x, re.I)) for x in v)/len(v):.0%}" for k, p in kw.items()))
