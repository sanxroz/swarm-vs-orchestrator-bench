# Swarm vs orchestrator: final plan for an autonomous run

## The theory we test
- Main claim: for day-to-day engineering tasks, the coordination pattern matters less than total compute and task structure.
- Literature prior: coordination helps on parallelizable work and hurts on sequential work. The best cost results use a strong planner with cheap workers.
- H1: a single agent given 4x the budget (A4) matches or beats a 4-agent swarm on resolve rate.
- H2: the orchestrator wins on decomposable tasks (many files touched). The swarm only competes on hard single-bug tasks.
- H3: untrained swarms under-communicate. If 30% or more of agents stay silent, the swarm collapses into independent voting (C is about D).
- H4: cost per resolved task favors the single agent unless a pattern lifts resolve rate by 10+ points, the gap 100 instances can reliably show.
- H5: a strong planner with cheap workers (B2) gives the best cost per resolved task of the multi-agent arms. The leaderless swarm (C) is the least cost-effective.
- Each hypothesis can fail. A swarm win on any model is a finding, not an error.
- Writing the predictions down now keeps us honest: H1 to H4 are frozen before any agent runs.

## Tasks
- Set 1: 100 SWE-bench Verified instances, stratified by repo and difficulty.
- Set 2: 50 fresh post-cutoff tasks (SWE-rebench or similar). If none is usable, Set 1 only and say so.
- Scope: SWE-bench issues are day-to-day work. We do not claim anything about big projects.
- Phase 2, later: code review on reverted real bug fixes from cubic repos.
- Phase 3, small and optional: one long-horizon build task, to see whether the day-to-day result flips at project scale.
- Label every instance by decomposability (files touched, independent subtasks) before running, so H2 can be tested.

## Arms
- A single agent. A4 single agent with 4x the budget. B orchestrator with 3 workers.
- B2 orchestrator with a strong lead and 3 cheap workers (for example GLM-5.3 or Luna leading, DeepSeek or Qwen working). This is the pattern industry reports as cost-effective.
- C swarm of 4 peers on a shared board. D four independent agents. Optional E planner, implementer, reviewer.
- Mixed-model teams are allowed only in B2. Every other arm uses one model.
- Same tools, prompt, reasoning effort and token cap per arm. Reasoning tokens count.
- Metrics: per-agent resolve rate, selected-patch resolve rate (mechanical rule, no oracle), cost per resolved task, p50 and p95 time, messages, silent-agent rate.

## Models
- OpenAI `gpt-6-luna` on the API with your $100 credit. The Plus login is out: it is at 100% of both the 5-hour and weekly limits, and an undocumented endpoint is a weak base for a result you plan to share.
- Open-weight on Cloudflare-hosted models, with $200 per model (the $10K credit does not cover Workers AI): `deepseek-v4.1-flash-1214` for replicates, `glm-5.3` only as the B2 lead, `qwen3.8-27b` if budget remains.
- Anthropic `claude-haiku-5-5`, in. Hard cap $200. The credit expires Jan 8, 2027, so every Haiku run finishes by Jan 7.
- Haiku is not assumed to be the headline. The pilot decides. Haiku stays only if it resolves 25% to 75% of the pilot instances.
- Step 0 pilot picks the headline model: single agent on 30 instances, the one closest to 50% resolved.
- The pilot also measures real tokens per run. Instance count n is then set so the headline run fits its cap.
- Upper-bound cost of all six arms per instance-seed: about $2.70 Haiku and Luna, $8 DeepSeek, $12 Qwen, $37 GLM-5.3.
- At those bounds, Haiku fits about 60 instances at 1 seed inside $200. Real usage is probably lower, so n may rise.
- These bounds ignore prompt caching. Cached input is 10x to 50x cheaper on these models and agent loops are mostly cached. The pilot measures the real cost.
- Smaller n widens the smallest visible gap, so the 10-point threshold may become 12 to 13. Decide after the pilot.

## Infrastructure
- Cloudflare Containers `standard-3`, Epoch images copied by `skopeo`. One container per agent, with the agent loop and the tools running inside it. Python stdlib only, so no installs.
- A Worker is the control plane: it starts jobs, holds the swarm board and the orchestrator hand-offs, stores results and trajectories, and is polled from the Mac.
- A model-proxy Worker holds the provider keys as secrets. Containers only get a short-lived per-run token. The proxy counts tokens and refuses calls past each cap, so spend limits are enforced server-side.
- The Mac only launches and polls. It can sleep or go offline during runs.
- Unknown until the 1-instance pilot: max container lifetime. Runs are capped at 30 minutes and resumable.
- Backups: Daytona ($100), Modal ($30).

## Phases and gates
- P0 build (about 6 hours): driver, arms, scorer, token-protected sandbox endpoint.
- P1 image copy (about 3 hours): 8 copies in parallel, shared layers speed it up.
- P2 validation gate: gold patch passes and empty patch fails on all instances. Stop if more than 10% fail.
- P3 step 0 pilot (about 2 hours, about $90). P4 headline run (about 12 hours).
- P5 replicates on the other models (about 6 hours). P6 ablations on swarm size and fragility (about 4 hours).
- P7 report (about 3 hours): results doc with the cost versus resolve-rate chart, plus raw trajectories.

## Representativeness checks
- Calibration: our single-agent resolve rate per model must land near published numbers for the same model. A big gap means our harness is the problem.
- Sampling: instances drawn at random within strata of repo and difficulty, from a list frozen before any run.
- Contamination: compare Set 1 against the fresh Set 2. A large drop on Set 2 means memorization.
- Power: 100 paired instances can only see gaps of about 10 points. Smaller differences are reported as "not distinguishable".
- Seeds: 2 seeds per arm reduce run noise, but they do not add instances.
- Prompt sensitivity: rerun the best two arms with a reworded prompt and tool list. If the ranking flips, the result is a prompt effect.
- Families: the ranking must agree across OpenAI and open-weight models to be called general.
- Selection rule, thresholds and hypotheses are frozen before the first agent run.
- Read 10 trajectories per arm. Check the swarm board is really used.

## Autonomy rules
- Hard spend caps: Cloudflare sandboxes $500, Cloudflare models $200 each, OpenAI API $100, Anthropic $200. Stop at 80% of any cap and report.
- The Plus login is not used anywhere in the benchmark.
- Stop and report on a harness bug, a failed gate, or after three failed fixes of one problem.
- Delete public endpoints and idle containers after every phase. Provider keys never go into containers, only per-run proxy tokens. The ChatGPT login is never uploaded.
- Update `STATUS.md` after each phase: what passed, what it cost, what is next.
- No project-wide type checks. Agent concurrency stays within the cap, with no nested agents.

## Answers (settled Dec 20-21, 2026)
- The $100 OpenAI credit is on api.openai.com and lasts a year.
- The ChatGPT Plus login stays out of every benchmark run and every published number.
- Everything is published in `sanxroz/swarm-vs-orchestrator-bench`. The repo stays private until the report is ready. Keys, account IDs and local paths are removed first. MIT license unless the owner objects.
- The pilot picks the headline model. Haiku only if it resolves 25% to 75% of the pilot instances.

## Limits to state in the report
- Python-heavy bug fixing, not code review. Verified is public. 100 instances only shows medium-to-large gaps.
- This is an individual test you plan to share. Everything must be rerunnable with a normal API key, so no login tokens and no undocumented endpoints.
- The shared report lists the harness, instance lists, prices, per-arm costs, and these limits.
