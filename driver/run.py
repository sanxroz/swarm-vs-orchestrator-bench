#!/usr/bin/env python3
"""Run benchmark jobs. The Mac only launches and polls; agents and tests run in Cloudflare containers.
Usage: run.py <experiment> <plan.json> [--live N]
plan.json: list of {instance, arm, model, seed, config:{...}, worker_model?}
Results: results/<experiment>.jsonl (one line per job; resumable)."""
import json, os, sys, time, threading, concurrent.futures as cf
sys.path.insert(0, os.path.dirname(__file__))
from ctl import api, root

LIVE = int(sys.argv[sys.argv.index("--live") + 1]) if "--live" in sys.argv else 24
lock = threading.Lock()


class WSem:
    """Weighted semaphore; acquires all permits atomically (no partial holds, so no deadlock)."""
    def __init__(self, n): self.n, self.c = n, threading.Condition()
    def acquire(self, w):
        with self.c:
            while self.n < w: self.c.wait()
            self.n -= w
    def release(self, w):
        with self.c: self.n += w; self.c.notify_all()


sem = WSem(LIVE)
_start = {"t": 0.0}; _start_lock = threading.Lock()


def throttle(gap=1.5):
    with _start_lock:
        d = _start["t"] + gap - time.time()
        if d > 0: time.sleep(d)
        _start["t"] = time.time()
WEIGHT = {"A": 1, "A4": 1, "B": 4, "B2": 4, "BF": 4, "C": 4, "D": 4}
SHORT = {"openai/gpt-6-luna": "luna", "anthropic/claude-haiku-5-5": "haiku", "anthropic/claude-sonnet-5-5": "sonnet", "cf/@cf/deepseek-ai/deepseek-v4.1-flash-1214": "dsv4", "cf/@cf/zai-org/glm-5.3": "glm", "cf/@cf/qwen/qwen3.8-27b": "qwen"}


def wait(run_id, limit=3000):
    t0 = time.time()
    while time.time() - t0 < limit:
        try: r = api(f"/admin/run?id={run_id}")
        except Exception: time.sleep(10); continue
        if r and r["status"] != "active": return r
        time.sleep(15)
    return None


def launch_wait(body, retries=8):
    r = None
    for k in range(retries + 1):
        b = dict(body, run_id=body["run_id"] + (f"~{k}" if k else ""))
        throttle()
        try: api("/admin/launch", b)
        except Exception:
            time.sleep(min(90, 15 * (k + 1))); continue  # capacity / rate-limit errors: back off and retry
        r = wait(b["run_id"])
        if r and r["status"] == "finished": return r
        if r and r.get("finished") and r["finished"] - r["created"] > 120: return r  # died late: a real failure, do not retry
        time.sleep(min(90, 15 * (k + 1)))
    return r


def agent_body(job, gid, run_id, role, extra=None):
    cfg = dict(job.get("config", {})); cfg.update(extra or {})
    if job.get("worker_model"): cfg["worker_model"] = job["worker_model"]
    return {"run_id": run_id, "group_id": gid, "instance_id": job["instance"], "arm": job["arm"], "role": role, "mode": "agent",
            "model": job["model"], "budget": job.get("budget", 3.0), "config": cfg}


def eval_patch(job, gid, run_id, patch):
    if not (patch or "").strip(): return {"applied": "empty", "resolved": False}
    r = launch_wait({"run_id": run_id + ".eval", "group_id": gid, "instance_id": job["instance"], "arm": "eval", "role": "eval", "mode": "eval",
                     "model": "none", "budget": 0.01, "config": {"patch": patch, "eval_timeout": 1500}})
    from score import grade
    return grade(r) if r else {"resolved": False, "reason": "eval run missing"}


def do_job(exp, job):
    arm = job["arm"]
    gid = f"{exp}.{arm}.{SHORT.get(job['model'], 'm')}.{job['instance']}.s{job.get('seed', 0)}"
    w = WEIGHT[arm]
    sem.acquire(w)
    try:
        runs = []
        if arm in ("C", "D"):
            n = 4
            bodies = [agent_body(job, gid, f"{gid}.p{i}", "peer" if arm == "C" else "solo") for i in range(n)]
            with cf.ThreadPoolExecutor(n) as ex: runs = list(ex.map(launch_wait, bodies))
        else:
            extra = {"token_cap": job.get("config", {}).get("token_cap", 1_500_000) * 4} if arm == "A4" else {}
            role = "lead" if arm in ("B", "B2", "BF") else "solo"
            runs = [launch_wait(agent_body(job, gid, f"{gid}.r0", role, extra))]
        out_agents = []
        for r in runs:
            res = json.loads(r["result"]) if r and r.get("result") else {}
            out_agents.append({"run_id": r["run_id"] if r else None, "status": r["status"] if r else "missing", "stop": res.get("stop"), "patch": res.get("patch", ""),
                               "usage": res.get("usage"), "wall_s": res.get("wall_s"), "spawned": res.get("spawned")})
        # eval every agent's patch (per-agent resolve rate); selection for C/D is added in analysis
        def ev(a): a["eval"] = eval_patch(job, gid, a["run_id"] or gid, a["patch"]); return a
        with cf.ThreadPoolExecutor(len(out_agents)) as ex: out_agents = list(ex.map(ev, out_agents))
    finally:
        sem.release(w)
    allruns = api(f"/admin/runs?group={gid}")
    cost = sum(x["spent"] for x in allruns)
    invalid = any(a["status"] != "finished" or a["stop"] is None or str(a["stop"]).startswith("api_error") for a in out_agents) or any(a["eval"].get("reason", "").startswith("no eval") for a in out_agents)
    rec = {"job": gid, "invalid": invalid, "exp": exp, "instance": job["instance"], "arm": arm, "model": job["model"], "seed": job.get("seed", 0), "cost_usd": round(cost, 5),
           "n_runs": len(allruns), "agents": [{k: v for k, v in a.items() if k != "patch"} | {"patch_len": len(a["patch"] or "")} for a in out_agents]}
    os.makedirs(f"{root}/results/patches", exist_ok=True)
    json.dump([a["patch"] for a in out_agents], open(f"{root}/results/patches/{gid}.json", "w"))
    with lock, open(f"{root}/results/{exp}.jsonl", "a") as f: f.write(json.dumps(rec) + "\n")
    return rec


if __name__ == "__main__":
    exp, plan = sys.argv[1], json.load(open(sys.argv[2]))
    done = set()
    fp = f"{root}/results/{exp}.jsonl"
    if os.path.exists(fp): done = {json.loads(l)["job"] for l in open(fp) if not json.loads(l).get("invalid")}
    def gid(j): return f"{exp}.{j['arm']}.{SHORT.get(j['model'], 'm')}.{j['instance']}.s{j.get('seed', 0)}"
    todo = [j for j in plan if gid(j) not in done]
    print(f"{len(todo)} jobs to run, {len(done)} done", flush=True)
    with cf.ThreadPoolExecutor(min(len(todo) or 1, int(sys.argv[sys.argv.index("--threads") + 1]) if "--threads" in sys.argv else 16)) as ex:
        def safe(j):
            try: return do_job(exp, j)
            except Exception as e:
                print("JOB ERROR", gid(j), repr(e)[:200], flush=True); return None
        for rec in ex.map(safe, todo):
            if rec is None: continue
            ag = rec["agents"]
            print(rec["job"], "INVALID" if rec["invalid"] else "", "cost", rec["cost_usd"], "resolved", [a["eval"].get("resolved") for a in ag], flush=True)
