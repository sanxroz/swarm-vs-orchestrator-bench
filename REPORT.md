# Swarm vs orchestrator vs one agent: what is worth paying for?

**Short answer.** On Python bug fixing (SWE-bench Verified plus 50 newer SWE-rebench tasks), no coordination pattern beat one agent that was given the same total token budget. Across 2918 scored jobs, every gap between a team and a single agent was inside noise; the one apparent exception (a DeepSeek swarm and 4x-budget single agent beating a plain single agent) disappears once tasks where DeepSeek looked up the upstream fix over the open network are removed (see Validity). Teams cost 1.7x to 5x more per job. If you have budget to spend, raise one agent's token cap before you build a team. Read `ANALYSIS.md` for why.

Written 2026-12-24. Pre-registration: `PREREG.md` (written before the first headline run; deviations listed at the end of that file and repeated below).

## What was run

| Arm | What it is |
|---|---|
| A | One agent. |
| A4 | One agent with 4x the token cap. The fair "same compute" control. |
| B | Orchestrator: a lead that must spawn at least 2 workers (up to 3), then merges. |
| BF | Same as B but the lead decides whether to delegate. Reported only to see what leads do on their own. |
| B2 | B with a strong lead (GLM 5.3) and cheap workers (GPT-6 Luna). |
| C | Swarm: 4 leaderless peers on a shared board (`board_post`; new posts are appended to each peer's tool results). |
| D | 4 independent agents, no board. |

Same tools, prompt, reasoning effort (medium), wall-clock limit (25 min) and per-agent token cap (1M prompt+completion) in every arm, except A4. C and D return one patch chosen by agreement: the patch whose changed lines are most similar (Jaccard) to the others' patches. No hidden tests are used for selection. The best-of-4 number is an upper bound, never a headline.

Data. Set 1: 100 SWE-bench Verified tasks stratified by repo and difficulty (2 dropped because their gold patch failed the gate, 98 used). Set 2: 50 tasks from the newest SWE-rebench leaderboard (created 2026-02 to 2026-05); all 64 candidates passed the gold-patch gate and the first 50 were frozen. Each agent ran in its own Cloudflare container inside the official instance image. Scoring runs the official test spec in a fresh container.

Models. Haiku 5.5 (headline, picked by the pre-registered pilot: closest to 50%), GPT-6 Luna (OpenAI replicate), DeepSeek V4.1 Flash on Workers AI (open-weight replicate). Sonnet 5.5 and GLM 5.3 appear only in small side runs.

## Results

Resolve rate per agent (mean over agents for team arms), all 148 tasks. Haiku has two seeds (296 jobs per arm); Luna and DeepSeek have one seed. Cost is list price, tokens counted by the proxy.

| Model | A | A4 | B | C | D |
|---|---|---|---|---|---|
| Haiku 5.5 (n=296) | 65.5% | 65.5% | 64.2% | 65.3% | 65.8% |
| GPT-6 Luna (n=148) | 64.9% | 67.6% | 65.5% | 68.2% | 66.2% |
| DeepSeek V4.1 Flash (n≈100, 50+50 mixed) | 75.0% | 81.8% | 70.0% | 82.4% | 77.0% |

Cost per job (USD): Haiku A 0.0053, B 0.0090, C 0.0204, D 0.0224. Luna A 0.0083, B 0.0220, C 0.0381, D 0.0413. DeepSeek A 0.068, B 0.192, C 0.261, D 0.332. Cost per resolved task is 1.7x to 5x higher for every team arm than for A.

Paired difference versus A (95% bootstrap interval over tasks; the sign test on discordant tasks is in `results/analysis/`):

| Model | A4 | B | C | D |
|---|---|---|---|---|
| Haiku (n=148) | +0.0 [-3.0, +3.0] | -1.4 [-5.1, +2.0] | -0.5 [-3.0, +1.9] | +0.3 [-1.8, +2.1] |
| Luna (n=148) | +2.7 [-3.4, +8.8] | +0.7 [-4.7, +6.1] | +2.9 [-1.9, +7.8] | +1.4 [-3.2, +5.9] |
| DeepSeek (n≈100) | +6.1 [0.0, +13.1] | -5.0 [-13.0, +3.0] | +6.9 [+0.5, +13.8] | +2.0 [-3.2, +7.5] |
| DeepSeek, 30 leak-affected tasks removed (n≈70) | +5.8 [-1.4, +14.5] | -8.6 [-17.1, 0.0] | +5.5 [-1.1, +12.5] | +2.9 [-1.8, +7.9] |

Selected patch (agreement rule) vs the average agent: Haiku C 65.1%, D 64.9%; Luna C 68.0%, D 68.2%; DeepSeek C 82.7%, D 77.0%. Best-of-4 upper bound: Haiku 71.2/74.7, Luna 72.8/75.0, DeepSeek 87.8/86.0 (C/D). Picking by agreement recovers none of that gap on Haiku or Luna.

## Hypotheses

- **H1 (A4 matches a team; a team needs +10 points to count).** Supported. No team arm beat A4 on any model, and no team arm beat A by 10 points anywhere. On DeepSeek, C beat A by 6.9 points (5.5, interval including zero, once leak-affected tasks are removed) but A4 beat A by about the same at a quarter of the cost, so compute explains the gain, not coordination.
- **H2 (B helps on multi-file tasks only).** Not supported. Haiku multi-file (n=48 per arm): B -3.1 [-12.5, +5.2] vs A; Luna multi-file: B +2.1 [-10.4, +14.6]. Single-file: B -0.5 and 0.0. No arm helps more on multi-file tasks than on single-file ones.
- **H3 (a swarm that under-communicates is no better than D).** Supported. 92% of Haiku peers never posted to the board, and Haiku C equals D (65.3 vs 65.8). Luna peers post often (4% silent, 1.7 posts per peer) and C still ties D (68.2 vs 66.2). DeepSeek is the only place C > D (82.4 vs 77.0; 54% silent peers), a +5-point gap that the interval cannot separate from zero.
- **H4 (cost per resolved task favors the single agent).** Supported. A or A4 is cheapest per resolved task on every model (A4 on DeepSeek, where the cap binds). A4 costs about 1.0x to 1.1x of A per job.
- **H5 (B2 is the best-value team and C the worst).** Refuted. On 60 shared tasks, B2 (GLM lead, Luna workers) resolved 75.0% at $0.487 per job; Luna A resolved 71.7% at $0.009 and Luna B 71.7% at $0.023. B2 is 50x the cost of A for 3 points. The cost is the lead's long context, not the cheap workers. C and D are the most expensive teams per resolved task because they multiply four runs.

## Other findings

- **Leads do not delegate on their own.** Under BF (Haiku, 100 jobs) leads spawned 0.01 workers per job and scored 61.0%, i.e. a single agent. Forcing delegation (B) added cost and no accuracy. This is why B and B2 require delegation (deviation below).
- **Same-task outcomes are mostly decided by the task.** Haiku A on seed 0 vs seed 1: 116 of 148 patches differ, yet only 4 tasks flip between resolved and unresolved. Rerunning the same agent adds little; D's four runs are far less independent in outcome than in text. This is also why best-of-4 is only 6 to 9 points above the mean.
- **Where the token cap binds, a bigger cap pays.** DeepSeek A hit the token cap or wall clock on 21% of runs (A4: 8%), and A4 gained 6 points. For Haiku and Luna the cap rarely binds (under 3%) and A4 changed nothing.
- **Set 2 is harder, and the models rank the same.** Haiku A: 75.0% on Set 1 vs 47.0% on Set 2; Luna 71.4 vs 50.0; DeepSeek 90.0 vs 60.0. No arm closes that gap. The drop is consistent with contamination of Verified plus harder fresh tasks, but this study cannot separate the two (Set 2 is newer than the models' training data only by publication date of the leaderboard, not guaranteed per task).
- **Sonnet 5.5 side run (20 tasks).** A 80.0% at $0.122 per job; B 65.0% at $0.130. Luna and Haiku on the same 20: A 80.0 and 60.0. Too small to conclude anything beyond "no sign that a stronger model benefits from a team".
- **Wall clock.** B is the slowest arm (Haiku p50 67 s vs 38 s for A; DeepSeek p50 1013 s vs 358 s) because the lead waits for workers. C and D run in parallel and are about as fast as A at the median.
- **The three model families agree** on the main point: no team arm beats A4, and a single agent (A or A4) is cheapest per resolved task.

## What the traces show (7,700 trajectories)

Scripts: `driver/traces.py`, `driver/traces2.py`; outputs in `results/analysis/traces_*.txt`. These are descriptive; the first two points are mechanisms that explain the null results, the rest are observations.

1. **The Haiku orchestrator is a single agent with extra cost.** Leads spawn 1.9 to 2.0 workers (forced) but call `apply_worker_patch` in 0.00 to 0.06 of runs (6 of 296 leads) and write their own fix in 98% of runs. Worker output is read, then ignored. Luna leads apply a worker patch in 20 to 28% of runs and score the same with or without it (67.6% vs 64.9%).
2. **DeepSeek orchestrator results are a process effect, not a coordination effect.** 44 of 100 DeepSeek leads applied a worker patch and 93% of those resolved; the 56 that wrote their own resolved 52%, with 21% ending on an empty patch (cap or wall clock while waiting; p50 wall 1013 s vs 358 s for A). That is a selection effect (leads that finish are the ones that merge), so read it as "the lead stalls", not "merging helps".
3. **A swarm does not diversify; it converges slightly.** Mean pairwise overlap of changed lines among the four patches: Luna C 0.51 vs D 0.44, DeepSeek C 0.53 vs D 0.48, Haiku C 0.46 vs D 0.45. All four agents solve the task in 74.5% (DeepSeek C vs 68.0% D), 62.8% (Luna C vs 57.7%), 59.3% (Haiku C vs 59.6%) of tasks; the share of tasks nobody solves (12 to 29%) is about the same for C and D. Teams mostly rediscover the same fix, which is why best-of-4 is only 6 to 9 points above the mean.
4. **The failure mode is the same in every arm.** 32 to 35% of Haiku and Luna runs apply cleanly and fail the tests; empty patches are 0 to 3%. No patch failed to apply anywhere. Extra agents do not change the mix, so the missing ingredient is correctness on the hidden tests, not effort or coverage. DeepSeek differs: 14% of its single-agent runs end with an empty patch (cap or wall clock), and the swarm or A4 cut that to 3 to 8%.
5. **Agents that resolve a task do it with fewer turns.** Haiku: 7.4 to 9.3 turns on resolved runs vs 9.8 to 12.9 on unresolved ones, in every arm. Luna: 16.4 to 20.5 vs 24.3 to 27.6. Long runs are a signal that the agent is lost, not that it is working harder toward a fix.
6. **Board content, Luna.** 1,004 posts across 148 tasks, mean 270 to 287 characters: 52 to 57% report a patch, 51 to 52% mention tests, 24 to 25% state a root cause, only 6% warn or deconflict. Peers broadcast status; they do not divide the work. Haiku and DeepSeek post less (8% of Haiku peers post; DeepSeek 46%), but DeepSeek posts are longer (589 characters, 94% report a patch, 91% mention tests).
7. **Haiku edits through shell heredocs.** In single-agent runs 668 bash calls vs 17 uses of `edit_file`. Edit-tool counts therefore understate its edits; this is why the edit-tool numbers in `traces_behavior.txt` are shown only as a diagnostic.

## Validity: the sandbox had open internet (found during trace review)

The containers were created with outbound internet (the agent needs it only to reach the proxy). Nothing in the prompt mentions it, but agents can use it. A trace search (`driver/leaks.py`, `driver/leaks2.py`) found:

- Haiku and Luna almost never use it (about 1 to 2% of runs fetch anything, and none ever displayed the gold fix).
- DeepSeek uses it in 24 to 30% of runs: it clones the upstream repository, queries the GitHub API, searches commit history for the fix commit, and pulls newer package releases. In 5 to 12% of its runs (per arm) a command output contained at least half of the gold patch's added lines (lower bound; only lines of 25+ characters were counted). Those runs resolved 97 to 100%. 30 tasks are affected in at least one DeepSeek run.
- Removing those 30 tasks, DeepSeek A is 74.3% (it was 75.0%), so the headline level hardly moved, but the arm comparisons change: swarm vs single is +5.5 [-1.1, +12.5] instead of +6.9 [+0.5, +13.8], and the orchestrator is -8.6 [-17.1, 0.0]. On the removed tasks alone DeepSeek A scores 76.7% vs Haiku 50.0%, on the other 70 tasks 74.3% vs 65.7%. So DeepSeek's lead over Haiku is real but about 6 points smaller than the raw numbers say.

The detector misses other forms of lookup (reading upstream code without printing it, installing a newer release). Treat DeepSeek absolute numbers as an upper bound. Haiku and Luna numbers are not affected in any way we could detect. A DeepSeek rerun with the network cut for agent commands is the clean fix and is not yet done.

## Limits

Python bug fixing only (no review, greenfield or long-horizon work). Three models, small ones; a frontier model may use a team better, and Sonnet is only a 20-task check. n=148 gives about a ±5-point interval per model; a true effect below 5 points is not excluded. One seed for Luna and DeepSeek. Prompts are identical across arms and were not tuned for teams; a team prompt tuned per task could do better, which this study does not test. The swarm is untrained and uses a plain shared board. DeepSeek ran through Workers AI, whose API errors forced reruns (see below), and its A arm lost 21% of runs to caps.

## Deviations from the pre-registration

1. B and B2 require the lead to spawn at least 2 workers; BF added. (Shakedown: 0 of 6 free-choice leads delegated. Decided before any headline run.)
2. Selection rule for C and D changed from "patch that adds a reproduction test" to the agreement rule. 0 of 432 pilot patches contained a reproduction file, so the original rule was unusable. Decided before analyzing any C/D result.
3. Jobs whose agents ended on a provider API error were marked invalid and rerun (never scored as failures). 3 DeepSeek jobs still had errors after retries and are excluded (n shows in each table). Retries in the agent were made more patient (12 attempts, up to 90 s) after the first batch showed provider 403/429 bursts. Marked-invalid lines remain in `results/*.jsonl` with `invalid: true` for audit.
4. Statistics: the bootstrap resamples tasks (clusters over seeds and agents), and the significance test is the exact sign test on tasks whose resolve rate differs. For single-patch arms this equals McNemar.
5. Set 2 uses the first 50 gold-gate-passing tasks of the 64 candidates, not a per-model post-cutoff filter.
6. The pre-registered rule "judge a model on Set 2 only if it resolves >75% of Set 1 in the pilot" applied to DeepSeek (90% in the pilot); it is reported on both sets as a replicate and is not the headline.

## Spend

OpenAI $20 of $100; Anthropic $25 of $200; Cloudflare models $126 (DeepSeek $96, GLM $28) plus about $62 of container time at list price. No cap reached 80%.

## Reproduce

`driver/worker/` is the control plane (a Cloudflare Worker plus per-run container classes); `driver/run.py` launches jobs from a plan file (`driver/mkplan.py`), `driver/analyze.py` and `driver/diag.py` produce the tables, and `results/` holds every job record, patches, per-experiment trajectories and the analysis outputs. Instance lists are in `instances/`. Keys, account ids and the control-plane URL are not included.
