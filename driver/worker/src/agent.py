# Agent + eval runner. Standard library only. Runs inside a SWE-bench instance container.
# Fetched at start-up from the control-plane Worker; it holds only a per-run token, never provider keys.
import os, sys, json, time, base64, gzip, subprocess, urllib.request as ur, urllib.error, traceback, threading

URL = os.environ["BENCH_URL"].rstrip("/")
TOK = os.environ["RUN_TOKEN"]
T0 = time.time()


def http(method, path, body=None, timeout=300, retries=6, cap=60):
    data = json.dumps(body).encode() if body is not None else None
    for i in range(retries):
        req = ur.Request(URL + path, data=data, method=method,
                         headers={"Authorization": "Bearer " + TOK, "content-type": "application/json", "user-agent": "bench-agent/1"})
        try:
            with ur.urlopen(req, timeout=timeout) as r:
                return r.status, json.loads(r.read() or b"null")
        except urllib.error.HTTPError as e:
            txt = e.read().decode("utf-8", "replace")
            if e.code in (402, 409, 400, 401):
                try: return e.code, json.loads(txt)
                except Exception: return e.code, {"error": txt}
            err = f"http {e.code} {txt[:200]}"
        except Exception as e:  # network / timeout
            err = repr(e)
        time.sleep(min(cap, 2 ** i * 2))
    return 599, {"error": err}


TASK = None
for _ in range(10):
    s, TASK = http("GET", "/task")
    if s == 200: break
    time.sleep(5)
assert TASK and TASK.get("run_id"), "no task"
CFG = TASK["config"]
REPO = TASK["repo_dir"] or "/testbed"
ACT = "source /opt/miniconda3/bin/activate && conda activate testbed >/dev/null 2>&1; " if os.path.exists("/opt/miniconda3/bin/activate") else ""
TRAJ = []  # full trajectory, uploaded gzip+b64 in chunks


def log(kind, **kw):
    TRAJ.append({"t": round(time.time() - T0, 1), "kind": kind, **kw})


def save_traj():
    raw = gzip.compress(json.dumps(TRAJ).encode())
    b = base64.b64encode(raw).decode()
    for i in range(0, len(b), 600_000):
        http("POST", "/traj", {"seq": i // 600_000, "body": b[i:i + 600_000]})


_n = [0]


def sh(cmd, timeout=120, cwd=REPO):
    # output goes through a file: reading a pipe lost pytest output inside the micro-VM
    _n[0] += 1
    f = f"/tmp/sh{_n[0]}.out"
    to = False
    try:
        p = subprocess.run(["bash", "-c", "{ " + ACT + cmd + "\n} > " + f + " 2>&1 < /dev/null"], cwd=cwd, timeout=timeout)
        rc = p.returncode
    except subprocess.TimeoutExpired:
        rc, to = 124, True
    try:
        out = open(f, errors="replace").read()
    except Exception:
        out = ""
    try: os.unlink(f)
    except Exception: pass
    return rc, out + (f"\n[timed out after {timeout}s]" if to else "")


def clip(s, n=8000):
    return s if len(s) <= n else s[: n // 2] + f"\n...[{len(s) - n} chars cut]...\n" + s[-n // 2:]


EXCL = "-- . ':(exclude)*.pyc' ':(exclude)*__pycache__*' ':(exclude)*.egg-info*'"
def snap_tree():
    sh(f"git add -A {EXCL} >/dev/null 2>&1")
    return sh("git write-tree")[1].strip()
BASE_TREE = None  # tree of the repo as found (images may carry build artifacts); the answer is the diff against it


def git_patch():
    if not BASE_TREE: return ""
    sh(f"git add -A {EXCL} >/dev/null 2>&1")
    _, out = sh(f"git diff --cached --binary {BASE_TREE}", timeout=60)
    return out


# ------------------------------------------------------------------ eval mode
def run_eval():
    patch = CFG.get("patch") or ""
    open("/tmp/model.patch", "w").write(patch)
    applied = "empty"
    if patch.strip():
        rc, out = sh("git apply -v /tmp/model.patch", cwd=REPO)
        applied = "git apply ok" if rc == 0 else None
        if applied is None:
            rc, out2 = sh("patch --batch --fuzz=5 -p1 -i /tmp/model.patch", cwd=REPO)
            applied = "patch ok" if rc == 0 else "apply failed: " + clip(out + out2, 2000)
    log_txt = ""; dbg = ""
    if applied in ("git apply ok", "patch ok") or CFG.get("gold"):
        open("/tmp/eval.sh", "w").write(TASK["eval_script"])
        rc, _ = sh("bash /tmp/eval.sh > /tmp/eval.out 2>&1", timeout=int(CFG.get("eval_timeout", 1500)), cwd=REPO)
        log_txt = open("/tmp/eval.out", errors="replace").read() if os.path.exists("/tmp/eval.out") else ""
        dbg = clip(log_txt, 12000) if CFG.get("debug") else ""
        a, b = log_txt.find(">>>>> Start Test Output"), log_txt.rfind(">>>>> End Test Output")
        if a != -1: log_txt = log_txt[a: b + 30 if b != -1 else a + 1_500_000]
        log_txt = clip(log_txt, 1_500_000)
    http("POST", "/result", {"kind": "eval", "applied": applied, "log": log_txt, "debug": dbg})


# ------------------------------------------------------------------ shell mode (diagnostics)
def run_shell():
    rc, out = sh(CFG["cmd"], timeout=int(CFG.get("timeout", 300)), cwd=CFG.get("cwd", "/"))
    http("POST", "/result", {"kind": "shell", "rc": rc, "out": clip(out, 400_000)})


# ------------------------------------------------------------------ agent mode
TOOLS = [
    {"name": "bash", "description": f"Run a bash command in the repository root ({REPO}); the project's Python environment is already active. State does not persist between calls.",
     "parameters": {"type": "object", "properties": {"command": {"type": "string"}, "timeout": {"type": "integer", "description": "seconds, default 120"}}, "required": ["command"]}},
    {"name": "read_file", "description": "Read a file with line numbers. Optional 1-based start/end line.",
     "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "start": {"type": "integer"}, "end": {"type": "integer"}}, "required": ["path"]}},
    {"name": "edit_file", "description": "Replace the single exact occurrence of old with new in a file. Fails if old is missing or not unique.",
     "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "old": {"type": "string"}, "new": {"type": "string"}}, "required": ["path", "old", "new"]}},
    {"name": "write_file", "description": "Create or overwrite a file with the given content.",
     "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]}},
    {"name": "submit", "description": "Finish. Call when your fix is complete; your current repository changes become your answer.",
     "parameters": {"type": "object", "properties": {"summary": {"type": "string", "description": "what you changed and why, 1-5 sentences"}}, "required": ["summary"]}},
]
BOARD_TOOL = {"name": "board_post", "description": "Post a message on the shared board that all peer agents see. Use it to share findings, claims of what you are trying, or warnings.",
              "parameters": {"type": "object", "properties": {"body": {"type": "string"}}, "required": ["body"]}}
LEAD_TOOLS = [
    {"name": "spawn_worker", "description": "Start a worker agent on its own fresh copy of the repository. It does the subtask and returns a summary and a patch. Returns a worker id immediately.",
     "parameters": {"type": "object", "properties": {"task": {"type": "string", "description": "self-contained instructions for the worker"}}, "required": ["task"]}},
    {"name": "wait_workers", "description": "Wait for workers to finish (up to timeout seconds) and return each one's status, summary and patch.",
     "parameters": {"type": "object", "properties": {"ids": {"type": "array", "items": {"type": "string"}}, "timeout": {"type": "integer"}}, "required": ["ids"]}},
    {"name": "apply_worker_patch", "description": "Apply a finished worker's patch to your repository copy.",
     "parameters": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}},
]
BASE_PROMPT = f"""You are a software engineer fixing a bug in a repository checked out at {REPO}.
Work like this: understand the issue, find the relevant code, reproduce the problem with a small script, make a minimal fix to the source (do not edit existing tests), re-run your reproduction, run the closest existing tests to check nothing broke, then call submit.
Your final answer is the set of changes in the repository when you call submit. Be efficient: prefer targeted searches (grep) over reading whole files."""
ROLE_PROMPT = {
    "solo": "",
    "lead": "\nYou are the lead. You may use up to 3 workers (spawn_worker). Decide yourself whether and how to split the work: workers are useful for independent subtasks such as investigating different areas, writing a reproduction, or implementing separable parts. Workers cannot see your files; give them self-contained instructions. You are responsible for the final result: merge worker patches with apply_worker_patch and verify, or do the work yourself.",
    "lead_required": "\nYou are the lead of an orchestrator-worker team. You MUST delegate: before you edit any file yourself, spawn at least 2 workers (up to 3) with distinct, self-contained subtasks, for example: (1) find the root cause and the exact code to change, (2) write a minimal reproduction script and the closest existing tests to run, (3) try a candidate fix. Then wait_workers, read their reports, merge with apply_worker_patch or make the change yourself, verify, and submit. You are responsible for the final result.",
    "worker": "\nYou are a worker spawned by a lead. Do only the subtask you were given, then call submit with a short summary of what you found or changed. Your repository changes are returned to the lead as a patch.",
    "peer": "\nYou are one of 4 peer agents working on the same issue, each in your own copy of the repository. There is no leader. A shared message board lets you coordinate: new posts from others appear in your tool results. Post when you learn something that helps the others (root cause, a promising approach, a dead end). You each submit your own final patch.",
}


def tool_defs():
    role = TASK["role"]
    t = list(TOOLS)
    if TASK["arm"] in ("C",): t.append(BOARD_TOOL)
    if role == "lead": t += LEAD_TOOLS
    return [{"type": "function", "function": d} for d in t]


def resolve(p):
    return p if os.path.isabs(p) else os.path.join(REPO, p)


board_seen = 0
spawned = []
usage = {"calls": 0, "prompt": 0, "cached": 0, "completion": 0, "cost": 0.0, "posts": 0}


def board_news():
    global board_seen
    if TASK["arm"] != "C": return ""
    s, rows = http("GET", f"/board/read?since={board_seen}")
    rows = [r for r in (rows or []) if isinstance(r, dict)] if s == 200 else []
    mine = TASK["run_id"]
    new = [r for r in rows if r["author"] != mine]
    if rows: board_seen = rows[-1]["seq"]
    if not new: return ""
    return "\n\n[board] " + "\n".join(f"{r['author']}: {r['body']}" for r in new)


def run_tool(name, a):
    try:
        if name == "bash":
            rc, out = sh(a["command"], timeout=min(int(a.get("timeout") or 120), 600))
            return clip(out or "(no output)") + (f"\n[exit {rc}]" if rc else "")
        if name == "read_file":
            lines = open(resolve(a["path"]), errors="replace").read().split("\n")
            s0, e0 = max(1, int(a.get("start") or 1)), int(a.get("end") or len(lines))
            return clip("\n".join(f"{i}\t{l}" for i, l in enumerate(lines[s0 - 1:e0], s0)), 12000)
        if name == "edit_file":
            p = resolve(a["path"]); s = open(p).read(); n = s.count(a["old"])
            if n != 1: return f"error: old text found {n} times (need exactly 1)"
            open(p, "w").write(s.replace(a["old"], a["new"], 1)); return "ok"
        if name == "write_file":
            p = resolve(a["path"]); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "w").write(a["content"]); return "ok"
        if name == "board_post":
            usage["posts"] += 1
            s, r = http("POST", "/board/post", {"author": TASK["run_id"], "body": a["body"]}); return "posted" if s == 200 else f"error {s}"
        if name == "spawn_worker":
            if len(spawned) >= 3: return "error: worker limit (3) reached"
            s, r = http("POST", "/spawn", {"task": a["task"]})
            if s != 200: return f"error {s} {r}"
            spawned.append(r["id"]); return f"started worker {r['id']}"
        if name == "wait_workers":
            ids = a["ids"]; end = time.time() + min(int(a.get("timeout") or 600), 900); res = []
            while True:
                s, rows = http("GET", "/spawn/status?ids=" + ",".join(ids)); rows = rows if s == 200 else []
                done = [r for r in rows if r["status"] != "active"]
                if len(done) == len(ids) or time.time() > end: break
                time.sleep(10)
            for r in rows:
                body = {}
                try: body = json.loads(r["result"]) if r.get("result") else {}
                except Exception: pass
                res.append(f"== {r['run_id']} [{r['status']}]\nsummary: {body.get('summary', '')}\npatch:\n{clip(body.get('patch', ''), 6000)}")
            return "\n\n".join(res) or "no workers found"
        if name == "apply_worker_patch":
            s, rows = http("GET", "/spawn/status?ids=" + a["id"])
            body = json.loads(rows[0]["result"]) if rows and rows[0].get("result") else {}
            if not body.get("patch"): return "error: worker has no patch"
            open("/tmp/w.patch", "w").write(body["patch"])
            rc, out = sh("git apply -v --3way /tmp/w.patch || git apply -v /tmp/w.patch"); return clip(out) + ("" if rc == 0 else "\n[apply failed]")
        return f"error: unknown tool {name}"
    except Exception as e:
        return f"error: {e!r}"


def chat(messages):
    body = {"model": TASK["model"], "messages": messages, "tools": tool_defs(), "max_completion_tokens": int(CFG.get("max_out", 16000)),
            "reasoning_effort": CFG.get("effort", "medium")}
    s, r = http("POST", "/v1/chat/completions", body, timeout=600, retries=12, cap=90)  # provider 403/429/5xx bursts: wait them out
    if s == 200:
        u = r.get("usage", {}); usage["calls"] += 1
        usage["prompt"] += u.get("prompt_tokens", 0); usage["completion"] += u.get("completion_tokens", 0)
        usage["cached"] += (u.get("prompt_tokens_details") or {}).get("cached_tokens", 0); usage["cost"] += r.get("_cost", 0)
    return s, r


def squeeze(messages):
    # mask old long tool outputs so context stays bounded (same rule for every arm)
    n = len(messages)
    for i, m in enumerate(messages):
        if m["role"] == "tool" and i < n - 24 and len(m["content"]) > 1500 and not m["content"].startswith("[old output"):
            m["content"] = f"[old output elided, {len(m['content'])} chars]"


def run_agent():
    global BASE_TREE
    BASE_TREE = snap_tree()
    role = TASK["role"]
    key = "peer" if TASK["arm"] == "C" else ("lead_required" if role == "lead" and TASK["arm"] in ("B", "B2") else role)
    sys_prompt = BASE_PROMPT + ROLE_PROMPT.get(key, "") + CFG.get("prompt_extra", "")
    if role == "worker": user = f"Overall issue (for context):\n{TASK['problem_statement']}\n\nYour subtask:\n{CFG['subtask']}"
    else: user = f"<issue>\n{TASK['problem_statement']}\n</issue>"
    messages = [{"role": "system", "content": sys_prompt}, {"role": "user", "content": user}]
    token_cap = int(CFG.get("token_cap", 1_500_000)); wall = int(CFG.get("wall_s", 1500)); max_turns = int(CFG.get("max_turns", 120))
    summary, stop = "", "submitted"
    for turn in range(max_turns):
        if usage["prompt"] + usage["completion"] > token_cap: stop = "token_cap"; break
        if time.time() - T0 > wall: stop = "wall_clock"; break
        squeeze(messages)
        s, r = chat(messages)
        if s == 402: stop = "budget:" + str((r.get("error") or {}).get("code")); break
        if s == 409: stop = "stopped"; break
        if s != 200: stop = f"api_error:{s}"; log("error", s=s, r=str(r)[:500]); break
        m = r["choices"][0]["message"]; messages.append(m)
        log("assistant", turn=turn, content=m.get("content"), calls=[{"n": c["function"]["name"], "a": c["function"]["arguments"][:3000]} for c in m.get("tool_calls", [])],
            usage=r.get("usage"), cost=r.get("_cost"))
        calls = m.get("tool_calls") or []
        if not calls:
            messages.append({"role": "user", "content": "Continue working, or call submit if your fix is complete."}); continue
        done = False
        for c in calls:
            try: a = json.loads(c["function"]["arguments"] or "{}")
            except Exception: a = {}
            if c["function"]["name"] == "submit":
                summary = a.get("summary", ""); out = "submitted"; done = True
            else: out = run_tool(c["function"]["name"], a)
            if not done: out += board_news()
            messages.append({"role": "tool", "tool_call_id": c["id"], "content": out})
            log("tool", n=c["function"]["name"], out=clip(out, 3000))
            if done: break
        if turn % 15 == 14: save_traj()
        if done: break
    else:
        stop = "max_turns"
    patch = git_patch()
    log("end", stop=stop, usage=usage)
    save_traj()
    http("POST", "/result", {"kind": "agent", "stop": stop, "summary": summary, "patch": patch, "usage": usage, "wall_s": round(time.time() - T0, 1),
                             "spawned": spawned, "turns": usage["calls"]})


try:
    {"eval": run_eval, "shell": run_shell, "agent": run_agent}[TASK["mode"]]()
except Exception:
    tb = traceback.format_exc()
    try:
        log("crash", tb=tb); save_traj(); http("POST", "/result", {"kind": "crash", "tb": tb, "patch": ""})
    except Exception:
        pass
    print(tb, file=sys.stderr)
