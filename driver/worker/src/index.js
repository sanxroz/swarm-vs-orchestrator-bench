// Control plane + model proxy for the swarm-vs-orchestrator benchmark.
// Containers (one per agent run) only ever hold a per-run token; provider keys stay here.
export * from "./classes.js";
import AGENT_PY from "./agent.py";

// USD per million tokens. cin = cached input read, cw = cache write (anthropic only).
const PRICE = {
  "openai/gpt-6-luna": { in: 0.10, cin: 0.01, out: 0.50 },
  "anthropic/claude-haiku-5-5": { in: 0.10, cin: 0.01, cw: 0.125, out: 0.50, longx: 5, long_at: 100000 },
  "anthropic/claude-sonnet-5-5": { in: 2.00, cin: 0.10, cw: 2.50, out: 10.00 },
  "cf/@cf/deepseek-ai/deepseek-v4.1-flash-1214": { in: 0.30, cin: 0.006, out: 1.20 },
  "cf/@cf/zai-org/glm-5.3": { in: 1.40, cin: 0.26, out: 4.40 },
  "cf/@cf/qwen/qwen3.8-27b": { in: 0.45, cin: 0.05, out: 3.20 },
};

const json = (o, status = 200) => new Response(JSON.stringify(o), { status, headers: { "content-type": "application/json" } });
const bearer = (req) => (req.headers.get("authorization") || "").replace(/^Bearer /, "");
const now = () => Math.floor(Date.now() / 1000);
const rid = (n = 16) => [...crypto.getRandomValues(new Uint8Array(n))].map((b) => b.toString(16).padStart(2, "0")).join("");

// ---------- model proxy ----------
function cost(model, u) {
  const p = PRICE[model];
  const cached = u.cached || 0, fresh = Math.max(0, u.input - cached - (u.cache_write || 0));
  let c = fresh * p.in + cached * p.cin + (u.cache_write || 0) * (p.cw ?? p.in) + u.output * p.out;
  if (p.longx && u.input > p.long_at) c *= p.longx;
  return c / 1e6;
}

function toAnthropic(b, model) {
  const sys = [], msgs = [];
  for (const m of b.messages) {
    if (m.role === "system") { sys.push({ type: "text", text: String(m.content) }); continue; }
    if (m.role === "tool") {
      const blk = { type: "tool_result", tool_use_id: m.tool_call_id, content: String(m.content || "(empty)") };
      const last = msgs[msgs.length - 1];
      if (last && last.role === "user") last.content.push(blk); else msgs.push({ role: "user", content: [blk] });
      continue;
    }
    if (m.role === "assistant") {
      const c = [];
      if (m.content) c.push({ type: "text", text: String(m.content) });
      for (const tc of m.tool_calls || []) c.push({ type: "tool_use", id: tc.id, name: tc.function.name, input: JSON.parse(tc.function.arguments || "{}") });
      if (!c.length) c.push({ type: "text", text: "." });
      msgs.push({ role: "assistant", content: c });
      continue;
    }
    const last = msgs[msgs.length - 1];
    const blk = { type: "text", text: String(m.content) };
    if (last && last.role === "user") last.content.push(blk); else msgs.push({ role: "user", content: [blk] });
  }
  const lastMsg = msgs[msgs.length - 1];
  if (lastMsg) lastMsg.content[lastMsg.content.length - 1].cache_control = { type: "ephemeral" };
  if (sys.length) sys[sys.length - 1].cache_control = { type: "ephemeral" };
  const out = { model, max_tokens: b.max_completion_tokens || b.max_tokens || 8192, messages: msgs };
  if (sys.length) out.system = sys;
  if (b.tools?.length) {
    out.tools = b.tools.map((t) => ({ name: t.function.name, description: t.function.description || "", input_schema: t.function.parameters || { type: "object", properties: {} } }));
    out.tools[out.tools.length - 1].cache_control = { type: "ephemeral" };
  }
  return out;
}
function fromAnthropic(r) {
  const text = r.content.filter((c) => c.type === "text").map((c) => c.text).join("");
  const calls = r.content.filter((c) => c.type === "tool_use").map((c) => ({ id: c.id, type: "function", function: { name: c.name, arguments: JSON.stringify(c.input) } }));
  const u = r.usage || {};
  const input = (u.input_tokens || 0) + (u.cache_read_input_tokens || 0) + (u.cache_creation_input_tokens || 0);
  return {
    id: r.id, model: r.model,
    choices: [{ index: 0, finish_reason: r.stop_reason === "tool_use" ? "tool_calls" : r.stop_reason === "max_tokens" ? "length" : "stop",
      message: { role: "assistant", content: text || null, ...(calls.length ? { tool_calls: calls } : {}) } }],
    usage: { prompt_tokens: input, completion_tokens: u.output_tokens || 0, prompt_tokens_details: { cached_tokens: u.cache_read_input_tokens || 0, cache_write_tokens: u.cache_creation_input_tokens || 0 } },
  };
}

async function callProvider(env, full, body) {
  const [prov, ...rest] = full.split("/");
  const model = rest.join("/");
  if (prov === "openai") {
    const input = [], instr = [];
    for (const m of body.messages) {
      if (m.role === "system") instr.push(String(m.content));
      else if (m.role === "user") input.push({ role: "user", content: String(m.content) });
      else if (m.role === "tool") input.push({ type: "function_call_output", call_id: m.tool_call_id, output: String(m.content || "(empty)") });
      else if (m._items) input.push(...m._items);
      else {
        if (m.content) input.push({ role: "assistant", content: String(m.content) });
        for (const tc of m.tool_calls || []) input.push({ type: "function_call", call_id: tc.id, name: tc.function.name, arguments: tc.function.arguments });
      }
    }
    const b = { model, input, store: false, include: ["reasoning.encrypted_content"], reasoning: { effort: body.reasoning_effort || "medium" },
      max_output_tokens: body.max_completion_tokens || body.max_tokens || 16000 };
    if (instr.length) b.instructions = instr.join("\n\n");
    if (body.tools?.length) b.tools = body.tools.map((t) => ({ type: "function", name: t.function.name, description: t.function.description || "", parameters: t.function.parameters || { type: "object", properties: {} } }));
    const r = await fetch("https://api.openai.com/v1/responses", { method: "POST", headers: { authorization: `Bearer ${env.OPENAI_API_KEY}`, "content-type": "application/json" }, body: JSON.stringify(b) });
    const j = await r.json();
    if (!r.ok) return { status: r.status, body: j };
    const text = j.output.filter((o) => o.type === "message").flatMap((o) => o.content).filter((c) => c.type === "output_text").map((c) => c.text).join("");
    const calls = j.output.filter((o) => o.type === "function_call").map((o) => ({ id: o.call_id, type: "function", function: { name: o.name, arguments: o.arguments } }));
    const u = j.usage || {};
    const out = { id: j.id, choices: [{ index: 0, finish_reason: calls.length ? "tool_calls" : j.status === "incomplete" ? "length" : "stop",
      message: { role: "assistant", content: text || null, ...(calls.length ? { tool_calls: calls } : {}), _items: j.output } }],
      usage: { prompt_tokens: u.input_tokens || 0, completion_tokens: u.output_tokens || 0, prompt_tokens_details: { cached_tokens: u.input_tokens_details?.cached_tokens || 0 }, reasoning_tokens: u.output_tokens_details?.reasoning_tokens || 0 } };
    return { status: 200, body: out, usage: { input: u.input_tokens || 0, cached: u.input_tokens_details?.cached_tokens || 0, output: u.output_tokens || 0 } };
  }
  if (prov === "anthropic") {
    const r = await fetch("https://api.anthropic.com/v1/messages", { method: "POST", headers: { "x-api-key": env.ANTHROPIC_API_KEY, "anthropic-version": "2023-06-01", "content-type": "application/json" }, body: JSON.stringify(toAnthropic(body, model)) });
    const j = await r.json();
    if (!r.ok) return { status: r.status, body: j };
    const o = fromAnthropic(j), u = o.usage;
    return { status: 200, body: o, usage: { input: u.prompt_tokens, cached: u.prompt_tokens_details.cached_tokens, cache_write: u.prompt_tokens_details.cache_write_tokens, output: u.completion_tokens } };
  }
  if (prov === "cf") {
    let j;
    try { j = await env.AI.run(model, { messages: body.messages, tools: body.tools, max_tokens: body.max_completion_tokens || body.max_tokens || 8192 }); }
    catch (e) { return { status: 503, body: { error: { message: "workers-ai: " + String(e).slice(0, 300) } } }; }
    const msg = j.choices?.[0]?.message || { role: "assistant", content: j.response ?? null, tool_calls: j.tool_calls?.map((t, i) => ({ id: t.id || `c${i}`, type: "function", function: { name: t.name || t.function?.name, arguments: typeof (t.arguments ?? t.function?.arguments) === "string" ? (t.arguments ?? t.function.arguments) : JSON.stringify(t.arguments ?? t.function?.arguments ?? {}) } })) };
    if (msg.tool_calls && !msg.tool_calls.length) delete msg.tool_calls;
    const u = j.usage || {};
    return { status: 200, body: { id: j.id || rid(8), choices: [{ index: 0, finish_reason: msg.tool_calls ? "tool_calls" : "stop", message: msg }], usage: { prompt_tokens: u.prompt_tokens || 0, completion_tokens: u.completion_tokens || 0 } },
      usage: { input: u.prompt_tokens || 0, cached: u.prompt_tokens_details?.cached_tokens || 0, output: u.completion_tokens || 0 } };
  }
  return { status: 400, body: { error: `unknown provider ${prov}` } };
}

async function proxy(req, env, run) {
  const body = await req.json();
  const full = body.model;
  if (!PRICE[full]) return json({ error: { message: `model not allowed: ${full}` } }, 400);
  if (run.spent >= run.budget) return json({ error: { message: "run budget exhausted", code: "budget_exhausted" } }, 402);
  const prov = full.split("/")[0];
  const cap = await env.DB.prepare("select cap, spent from caps where provider=?").bind(prov).first();
  if (!cap || cap.spent >= cap.cap) return json({ error: { message: `provider cap reached: ${prov}`, code: "cap_reached" } }, 402);
  const mcap = await env.DB.prepare("select cap, spent from caps where provider=?").bind(full).first(); // optional per-model cap
  if (mcap && mcap.spent >= mcap.cap) return json({ error: { message: `model cap reached: ${full}`, code: "cap_reached" } }, 402);
  const g = await env.DB.prepare("select status from runs where run_id=?").bind(run.run_id).first();
  if (g.status !== "active") return json({ error: { message: "run stopped", code: "stopped" } }, 409);
  const res = await callProvider(env, full, body);
  if (res.usage) {
    const c = cost(full, res.usage);
    await env.DB.batch([
      env.DB.prepare("update runs set spent=spent+? where run_id=?").bind(c, run.run_id),
      env.DB.prepare("update caps set spent=spent+? where provider=?").bind(c, prov),
      env.DB.prepare("update caps set spent=spent+? where provider=?").bind(c, full),
      env.DB.prepare("insert into calls(run_id,provider,model,in_tok,cached_tok,out_tok,cost,ts) values(?,?,?,?,?,?,?,?)")
        .bind(run.run_id, prov, full, res.usage.input, res.usage.cached || 0, res.usage.output, c, now()),
    ]);
    res.body._cost = c;
  }
  return json(res.body, res.status);
}

// ---------- launch ----------
async function launch(env, origin, p) {
  const inst = await env.DB.prepare("select cls from instances where instance_id=?").bind(p.instance_id).first();
  if (!inst) throw new Error("unknown instance " + p.instance_id);
  const token = rid(24);
  await env.DB.prepare("insert into runs(run_id,token,group_id,parent_id,instance_id,arm,role,mode,model,budget,config,status,created) values(?,?,?,?,?,?,?,?,?,?,?,'active',?)")
    .bind(p.run_id, token, p.group_id, p.parent_id || null, p.instance_id, p.arm, p.role || "solo", p.mode || "agent", p.model, p.budget, JSON.stringify(p.config || {}), now()).run();
  try {
    await env[inst.cls].getByName(p.run_id).go(p.run_id, { RUN_TOKEN: token, BENCH_URL: origin, RUN_ID: p.run_id });
  } catch (e) {
    await env.DB.prepare("update runs set status='launch_failed', result=? where run_id=?").bind(String(e), p.run_id).run();
    throw e;
  }
  return token;
}

// ---------- worker ----------
export default {
  async fetch(req, env) {
    const url = new URL(req.url), path = url.pathname;
    try {
      if (path.startsWith("/admin/")) {
        if (bearer(req) !== env.ADMIN_TOKEN) return json({ error: "unauthorized" }, 401);
        if (path === "/admin/instances" && req.method === "POST") {
          const rows = await req.json();
          await env.DB.batch(rows.map((r) => env.DB.prepare("insert or replace into instances(instance_id,cls,data) values(?,?,?)").bind(r.instance_id, r.cls, JSON.stringify(r))));
          return json({ ok: rows.length });
        }
        if (path === "/admin/caps" && req.method === "POST") {
          const c = await req.json();
          await env.DB.batch(Object.entries(c).map(([k, v]) => env.DB.prepare("insert into caps(provider,cap,spent) values(?,?,0) on conflict(provider) do update set cap=excluded.cap").bind(k, v)));
          return json({ ok: 1 });
        }
        if (path === "/admin/launch" && req.method === "POST") { await launch(env, url.origin, await req.json()); return json({ ok: 1 }); }
        if (path === "/admin/spend") {
          const caps = await env.DB.prepare("select * from caps").all();
          const act = await env.DB.prepare("select status, count(*) n from runs group by status").all();
          return json({ caps: caps.results, runs: act.results });
        }
        if (path === "/admin/runs") {
          const q = url.searchParams.get("group");
          const r = q ? await env.DB.prepare("select run_id,group_id,parent_id,instance_id,arm,role,mode,model,budget,spent,status,created,finished from runs where substr(group_id,1,?)=?").bind(q.length, q).all()
                      : await env.DB.prepare("select run_id,group_id,instance_id,arm,role,mode,model,budget,spent,status,created,finished from runs order by created desc limit 200").all();
          return json(r.results);
        }
        if (path === "/admin/run") {
          const r = await env.DB.prepare("select * from runs where run_id=?").bind(url.searchParams.get("id")).first();
          if (r) delete r.token;
          return json(r);
        }
        if (path === "/admin/traj") {
          const r = await env.DB.prepare("select seq,body from traj where run_id=? order by seq").bind(url.searchParams.get("id")).all();
          return json(r.results);
        }
        if (path === "/admin/stop" && req.method === "POST") {
          const { group } = await req.json();
          await env.DB.prepare("update runs set status='stopped', finished=? where substr(group_id,1,?)=? and status='active'").bind(now(), group.length, group).run();
          return json({ ok: 1 });
        }
        if (path === "/admin/purge" && req.method === "POST") {
          const { run_ids } = await req.json();
          await env.DB.batch(run_ids.flatMap((i) => [env.DB.prepare("delete from traj where run_id=?").bind(i)]));
          return json({ ok: run_ids.length });
        }
        return json({ error: "not found" }, 404);
      }

      // everything below needs a run token
      const run = await env.DB.prepare("select * from runs where token=?").bind(bearer(req)).first();
      if (!run) return json({ error: "unauthorized" }, 401);

      if (path === "/v1/chat/completions" && req.method === "POST") return proxy(req, env, run);
      if (path === "/agent.py") return new Response(AGENT_PY, { headers: { "content-type": "text/x-python" } });
      if (path === "/task") {
        const inst = JSON.parse((await env.DB.prepare("select data from instances where instance_id=?").bind(run.instance_id).first()).data);
        const cfg = JSON.parse(run.config);
        const t = { run_id: run.run_id, group_id: run.group_id, arm: run.arm, role: run.role, mode: run.mode, model: run.model, config: cfg,
          instance_id: run.instance_id, problem_statement: inst.problem_statement, repo_dir: inst.repo_dir, base_commit: inst.base_commit };
        if (run.mode === "eval") t.eval_script = inst.eval_script; // never shown to solving agents
        return json(t);
      }
      if (path === "/result" && req.method === "POST") {
        const b = await req.text();
        await env.DB.prepare("update runs set result=?, status=?, finished=? where run_id=?").bind(b, "finished", now(), run.run_id).run();
        return json({ ok: 1 });
      }
      if (path === "/traj" && req.method === "POST") {
        const b = await req.json();
        await env.DB.prepare("insert or replace into traj(run_id,seq,body) values(?,?,?)").bind(run.run_id, b.seq, b.body).run();
        return json({ ok: 1 });
      }
      if (path === "/board/post" && req.method === "POST") {
        const b = await req.json();
        const r = await env.DB.prepare("insert into board(group_id,run_id,author,body,ts) values(?,?,?,?,?)").bind(run.group_id, run.run_id, b.author || run.role, String(b.body).slice(0, 8000), now()).run();
        return json({ seq: r.meta.last_row_id });
      }
      if (path === "/board/read") {
        const since = +(url.searchParams.get("since") || 0);
        const r = await env.DB.prepare("select seq,author,body from board where group_id=? and seq>? order by seq").bind(run.group_id, since).all();
        return json(r.results);
      }
      if (path === "/spawn" && req.method === "POST") {
        const b = await req.json();
        const id = `${run.run_id}.w${rid(3)}`;
        await launch(env, url.origin, { run_id: id, group_id: run.group_id, parent_id: run.run_id, instance_id: run.instance_id, arm: run.arm, role: "worker",
          mode: "agent", model: b.model || JSON.parse(run.config).worker_model || run.model, budget: b.budget || run.budget, config: { ...JSON.parse(run.config), subtask: b.task, role_prompt: "worker" } });
        return json({ id });
      }
      if (path === "/spawn/status") {
        const ids = (url.searchParams.get("ids") || "").split(",").filter(Boolean);
        const out = [];
        for (const i of ids) {
          const r = await env.DB.prepare("select run_id,status,result from runs where run_id=? and parent_id=?").bind(i, run.run_id).first();
          if (r) out.push(r);
        }
        return json(out);
      }
      return json({ error: "not found" }, 404);
    } catch (e) {
      return json({ error: String(e && e.stack || e) }, 500);
    }
  },
};
