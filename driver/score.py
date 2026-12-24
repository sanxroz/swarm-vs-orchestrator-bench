#!/usr/bin/env python3
"""Grade finished eval runs with the swebench library. Usage: score.py <eval_run_id> [...]; prints json lines."""
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(__file__))
from ctl import api, root
from datasets import load_dataset
from swebench.harness.utils import make_test_spec
from swebench.harness.grading import get_eval_report
_ds = None
def spec_for(iid):
    global _ds
    mp = f"{root}/instances/meta/{iid}.json"
    if os.path.exists(mp):
        m = json.load(open(mp))
        if m.get("set") == 2:
            from swebench.types import TestSpec
            return TestSpec(instance_id=iid, image=m["image"], eval_script_list=[], repo=m["repo"], version=str(m["version"]), FAIL_TO_PASS=m["FAIL_TO_PASS"],
                            PASS_TO_PASS=m["PASS_TO_PASS"], log_parser="parse_log_pytest", eval_type="pass_and_fail")
    if _ds is None: _ds = {r["instance_id"]: r for r in load_dataset("SWE-bench/SWE-bench_Verified", split="test")}
    return make_test_spec(dict(_ds[iid]))
def grade(run):
    res = json.loads(run["result"] or "{}")
    iid = run["instance_id"]
    if res.get("kind") != "eval": return {"run_id": run["run_id"], "instance_id": iid, "resolved": False, "reason": "no eval result: " + str(res.get("kind") or run["status"])}
    cfgp = json.loads(run["config"]).get("patch", "")
    with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as f:
        f.write(res.get("log") or ""); path = f.name
    rep = get_eval_report(spec_for(iid), {"instance_id": iid, "model_patch": cfgp if cfgp.strip() else None}, path, True)[iid]
    os.unlink(path)
    return {"run_id": run["run_id"], "instance_id": iid, "applied": res.get("applied"), "resolved": bool(rep.get("resolved")), "report": {k: rep[k] for k in rep if k != "tests_status"}}
if __name__ == "__main__":
    for rid in sys.argv[1:]:
        print(json.dumps(grade(api(f"/admin/run?id={rid}"))))
