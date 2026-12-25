# swarm-vs-orchestrator-bench

Is a multi-agent team (orchestrator or swarm) worth its cost for day-to-day bug fixing, compared with one agent given the same token budget?

Read `REPORT.md` first (results, hypotheses, validity, limits, deviations), then `ANALYSIS.md` (how the harness worked and why runs fail or succeed). `PREREG.md` was written before the first headline run.

- `driver/worker/`: Cloudflare Worker (model proxy with per-run budgets, control plane, D1 ledger) and the stdlib-only agent (`src/agent.py`). One container per agent run, inside the official SWE-bench instance image.
- `driver/`: `mkplan.py` builds job plans, `run.py` launches and scores them, `analyze.py` and `diag.py` make the tables, `gate.py` checks gold patches, export tooling is kept private.
- `instances/`: the 100 + 50 task lists and the pilot subsets.
- `results/*.jsonl`: one record per job (agents, cost, eval result; `invalid: true` lines are kept for audit and excluded from analysis). `results/traj/`: all agent trajectories. `results/analysis/`: the tables in the report.

To rerun you need your own Cloudflare account, OpenAI and Anthropic keys, and `.env` with the variable names used in `driver/ctl.py`. Keys, account ids and the control-plane URL are removed from this export.
