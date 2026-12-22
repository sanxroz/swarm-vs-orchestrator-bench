# Swarm vs orchestrator benchmark

Read `PLAN.md` (design, gates, spend caps) and `STATUS.md` (where things stand) before any work.

- **You build and supervise the benchmark. You are not one of its arms.** Every arm runs on our own harness inside Cloudflare Containers. Never use Capy, Codex or Claude Code agents as an arm, and never solve a benchmark task yourself.
- **Stop for the owner's OK** after P0 plus one end-to-end smoke task, and again before P4. Spend at most $5 before the first OK. The caps in `PLAN.md` are hard limits.
- **Do not change** the hypotheses, thresholds, selection rule or frozen instance lists once an agent has run. If one looks wrong, stop and say so.
- **Keys** are only in `.env` in the owner's main checkout, never in a worktree. To find it: `"$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")/.env"`. If that file isn't there, ask the owner. Load it in the one command that needs it. Never print, copy or commit a key, and never put one in a container. Upload provider keys once with `wrangler secret put`.
- **Cloudflare:** the owner's Mac is already signed in through `wrangler`, with Workers, Containers and Workers AI access, so `CLOUDFLARE_API_TOKEN` can stay blank there. Making a real Workers AI call is still untested. Set `CLOUDFLARE_ACCOUNT_ID` from `.env` for every `wrangler` command.
- **Long runs live on Cloudflare**, resumable, so the owner's Mac can sleep. Do not hold a run open from a local process.
- Only touch Cloudflare resources this project created. Delete public endpoints and idle containers after every phase.
- One thread at a time deploys or changes shared Cloudflare resources.
- Report failures and null results plainly. A swarm win and a swarm loss are both findings.
- Update `STATUS.md` after each phase. Haiku runs must finish by January 7, 2027.
