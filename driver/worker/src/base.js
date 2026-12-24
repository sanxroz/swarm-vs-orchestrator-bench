import { Container } from "@cloudflare/containers";
const now = () => Math.floor(Date.now() / 1000);
// ---------- container base ----------
const BOOT = ["bash", "-c",
  `python3 -c "import os,urllib.request as u;r=u.Request(os.environ['BENCH_URL']+'/agent.py',headers={'Authorization':'Bearer '+os.environ['RUN_TOKEN'],'user-agent':'bench-boot/1'});exec(compile(u.urlopen(r).read(),'agent.py','exec'))"`];
export class Base extends Container {
  defaultPort = 8080;
  sleepAfter = "45m"; // backstop only: the agent exits by itself (wall-clock cap inside agent.py)
  enableInternet = true;
  async go(runId, envVars) {
    await this.ctx.storage.put("run_id", runId);
    await this.start({ envVars, entrypoint: BOOT });
  }
  async onStop(p) {
    const id = await this.ctx.storage.get("run_id");
    if (id) await this.env.DB.prepare("update runs set status='crashed', finished=?, result=? where run_id=? and status='active'").bind(now(), JSON.stringify({ kind: "stopped", exit: p }), id).run();
  }
}

