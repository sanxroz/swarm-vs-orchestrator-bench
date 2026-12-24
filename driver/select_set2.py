#!/usr/bin/env python3
"""Set 2 candidates: newest SWE-rebench-leaderboard tasks (created 2026-02-01..2026-05-12, the newest available), max 3 per repo, seed fixed.
Writes instances/set2_candidates.json and instances/meta/<id>.json (with eval script). Gate decides which ~50 survive."""
import json, os, random, ast, collections
from datasets import load_dataset
SEED, N = 20261225, 64
root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
def lit(x): return x if isinstance(x, (list, dict)) else ast.literal_eval(x)
rows = [r for r in load_dataset("nebius/SWE-rebench-leaderboard", split="test") if r["created_at"] >= "2026-02-01"]
rng = random.Random(SEED); rng.shuffle(rows)
per = collections.Counter(); sel = []
for r in sorted(rows, key=lambda r: r["instance_id"]) if False else rows:
    if per[r["repo"]] >= 3: continue
    per[r["repo"]] += 1; sel.append(r)
    if len(sel) >= N: break
def eval_script(r):
    ic = lit(r["install_config"]); base = r["base_commit"]
    files = sorted({l.split(" b/")[-1] for l in r["test_patch"].split("\n") if l.startswith("diff --git")})
    fl = " ".join(files)
    return "\n".join(["#!/bin/bash", "set -uxo pipefail", "cd /testbed", "git config --global --add safe.directory /testbed",
        f"git checkout {base} {fl}", f"git apply -v - <<'EOF_114329324912'\n{r['test_patch']}\nEOF_114329324912",
        ": '>>>>> Start Test Output'", ic["test_cmd"], "SWEBENCH_TEST_EXIT_CODE=$?", ": '>>>>> End Test Output'",
        'echo ">>>>> Test Exit Code: $SWEBENCH_TEST_EXIT_CODE"', f"git checkout {base} {fl}"]) + "\n"
os.makedirs(f"{root}/instances/meta", exist_ok=True); out = []
for r in sel:
    iid = r["instance_id"]
    meta = {"instance_id": iid, "repo": r["repo"], "version": r["version"], "FAIL_TO_PASS": lit(r["FAIL_TO_PASS"]), "PASS_TO_PASS": lit(r["PASS_TO_PASS"]),
            "patch": r["patch"], "difficulty": "n/a", "image": r["docker_image"], "set": 2, "created_at": r["created_at"], "problem_statement": r["problem_statement"],
            "base_commit": r["base_commit"], "eval_script": eval_script(r)}
    json.dump(meta, open(f"{root}/instances/meta/{iid}.json", "w"))
    out.append({"instance_id": iid, "repo": r["repo"], "image": r["docker_image"], "created_at": r["created_at"], "n_f2p": len(meta["FAIL_TO_PASS"]), "n_p2p": len(meta["PASS_TO_PASS"]),
                "gold_files": sum(1 for l in r["patch"].split("\n") if l.startswith("diff --git"))})
json.dump(out, open(f"{root}/instances/set2_candidates.json", "w"), indent=1)
print(len(out), collections.Counter(o["repo"] for o in out).most_common(5), min(o["created_at"] for o in out), max(o["created_at"] for o in out))
