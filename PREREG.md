# Pre-registration (written 2026-12-23, before any headline run)

Everything here is fixed before the headline runs start. Changes after that go in the "Deviations" section at the bottom, with a date and a reason. Smoke runs on `astropy__astropy-13236` (4 runs, 1 instance) happened before this file and are not evidence.

## Question
For day-to-day bug fixing, is a coordination pattern (orchestrator with workers, or leaderless swarm) worth its extra cost compared with one agent that gets the same total compute?

## Main claim
Coordination pattern matters less than total compute and task structure.

## Hypotheses
- H1: A4 (one agent, 4x token budget) resolves about as many tasks as a 4-agent swarm (C) or orchestrator (B). A coordination arm beats A4 only if the gap is at least 10 points on paired instances.
- H2: Orchestrator B beats single A on multi-file tasks (gold patch touches 2+ files) and is no better on single-file tasks. A swarm only competes on hard single-bug tasks.
- H3: An untrained swarm under-communicates. If at least 30% of peers never post, C is no better than D (4 independent agents).
- H4: Cost per resolved task favors the single agent unless a pattern lifts the resolve rate by at least 10 points.
- H5: Among multi-agent arms, B2 (strong lead, cheap workers) has the best cost per resolved task and C the worst.

## Arms (same tools, prompt, reasoning effort, per-agent token cap; reasoning tokens count)
A single agent. A4 single agent with 4x the token cap. B lead plus up to 3 workers; the lead is required to delegate (spawn at least 2 workers) before editing. BF is the same team with free choice, run only to report how often a lead delegates on its own. B2 as B but workers use a cheaper model (only mixed-model arm). C 4 peers on a shared board, no lead. D 4 independent agents (no board). Code: `driver/worker/src/agent.py`, `driver/run.py`.

## Data
Set 1: 100 SWE-bench Verified instances, stratified by repo x difficulty, seed 20261223 (`driver/select_set1.py`, `instances/set1.json`). Set 2: fresh post-cutoff tasks if a usable source is found; otherwise reported as missing, not replaced silently. A model that resolves more than 75% of Set 1 in the pilot is judged on Set 2 only.

## Metrics
Primary: resolve rate on paired instances (per-agent mean for multi-agent arms; selected patch reported separately). Selection rule for C and D, fixed before any result was analyzed: the patch most similar to the other agents' patches (sum of Jaccard similarity of changed lines; ties: smaller patch, then lowest agent index); no hidden-test oracle. Best-of-4 is never the headline. Secondary: cost per resolved task (all runs in the group, from proxy-counted tokens at list prices), tokens, p50/p95 wall-clock, messages, silent-agent rate.

## Statistics
Paired comparison per instance. Report differences with 95% bootstrap intervals (10,000 resamples over instances) and exact McNemar tests. No claim from a gap smaller than its interval. With 100 pairs the smallest gap we can reliably see is about 10 points. Two seeds on the headline model.

## Model choice
Headline model is picked by a pilot of single agents (A) on a fixed 30 instances (15 Set 1, 15 Set 2): the model closest to 50% resolved, and only if it lands between 25% and 75%. Cross-family replication on at least one open-weight model; the ranking of arms must agree across families to be called general.

## Stop rules
Stop and report at 80% of any provider cap, on a harness bug, on a failed gate (more than 10% of gold patches fail), or after three failed fixes of one problem. Anthropic runs finish by 2027-01-07.

## Stated limits
Python bug fixing, not code review or greenfield work. Verified is public and may be contaminated. Small n. Per-run caps and prompts are identical, but no prompt is tuned per arm.

## Deviations
- 2026-12-23 (before any headline run): in a shakedown of 6 free-choice lead runs (B, B2) the lead never spawned a worker, so B would have measured a single agent. B and B2 now require delegation; BF keeps the free-choice behavior. Shakedown runs are not evidence.
- 2026-12-23 (before analysis of any headline result): the selection rule based on agent-written reproduction tests could not be used, because 0 of 432 patches from C and D agents in the first main-run results contained a reproduction file (agents run reproductions inline or in /tmp). Replaced by the agreement rule above. Best-of-4 (any agent resolved) is reported only as an upper bound.
