# How the harness worked, and why the results look the way they do

Companion to `REPORT.md`. Everything here comes from `driver/worker/src/agent.py`, `driver/worker/src/index.js`, and the 7,700 trajectories in `results/traj/` (scripts: `driver/traces.py`, `traces2.py`, `why.py`, `leaks.py`, `leaks2.py`; outputs in `results/analysis/`). Numbers marked "lower bound" come from detectors that miss cases.

## 1. The harness

**One agent = one container.** A Cloudflare container started from the official SWE-bench instance image, repo at `/testbed`, the project's conda env active. A stdlib-only Python loop (`agent.py`) is downloaded from the control-plane Worker at boot with a per-run token. The agent never holds provider keys; every model call goes to the Worker's proxy, which counts tokens, prices them, enforces per-run, per-provider and per-model caps, and logs to D1.

**Tools (identical in every arm).**
- `bash(command, timeout)`: fresh shell per call (no state), default 120 s, max 600 s; output clipped to 8,000 chars (head and tail).
- `read_file(path, start, end)`: numbered lines, clipped to 12,000 chars.
- `edit_file(path, old, new)`: exact, unique replacement; `write_file(path, content)`.
- `submit(summary)`: ends the run. The answer is the repo's diff against the tree as found.
- Extra: `board_post` (swarm only); `spawn_worker`, `wait_workers`, `apply_worker_patch` (orchestrator lead only).

**No planning machinery.** There is no plan tool, no todo list, no separate planner. The only "plan" is the system prompt: understand the issue, find the code, reproduce with a small script, make a minimal fix without editing existing tests, re-run the reproduction, run the closest existing tests, then submit. Reasoning effort is medium; reasoning tokens count against the budget.

**Context handling.** Tool outputs older than the last 24 messages and longer than 1,500 chars are replaced with `[old output elided]`. If a model replies without a tool call, the harness answers "Continue working, or call submit". Limits per agent: 100 turns, 25 minutes wall clock, 1M cumulative prompt+completion tokens (each turn re-counts the whole context, so long runs hit the cap early).

**What the agent cannot see.** The hidden tests (`FAIL_TO_PASS`) and the gold patch. It can only verify against its own reproduction and the repo's existing tests. Scoring runs the official eval script in a fresh container.

**Roles.**
- *Solo (A, A4, D):* base prompt only.
- *Orchestrator (B):* the lead's prompt requires spawning at least 2 workers (up to 3) before editing, suggests splitting into root cause, reproduction, and candidate fix, then wait, merge or implement itself, verify, submit. Each worker is a full agent in its own container with its own repo copy, gets the issue plus a subtask text written by the lead, has the solo tools, and returns a summary and patch. `wait_workers` polls every 10 s (default wait 600 s, max 900) and returns status, summary and the patch clipped to 6,000 chars. `apply_worker_patch` runs `git apply --3way`. The lead's own repo state is the answer.
- *Swarm (C):* four peers, no leader, each in its own container and repo copy. The prompt says to post root cause, a promising approach, or a dead end. `board_post` writes to a shared table; before every tool result the harness appends any posts by others since the last read as `[board] <author>: <text>`. No locks, claims, shared files or votes. Each peer submits its own patch; a patch is chosen by agreement (largest summed line-overlap with the other three).
- *Independent (D):* four solo agents, no board.

**Management.** `driver/run.py` launches jobs from a plan, with a weighted semaphore (1 slot for one agent, 4 for a team), retries for container launch failures, and resumable result files. Jobs where an agent ended on a provider error are marked invalid and rerun, never scored as failures.

## 2. How the agents actually behave

Typical single run, from the trajectories: 2 to 4 `grep`/`sed -n` calls to find the code, one python heredoc that edits the file (in 98 Set 1 single-agent Haiku runs: 668 bash calls vs 17 `edit_file` calls), a reproduction or the closest test module, then `submit`. Turns per run: Haiku 10, Luna 19, DeepSeek 26. DeepSeek also runs 4 to 6 python scripts per task (Haiku 1 to 2) and takes more turns before it submits.

Nobody writes an explicit plan. Haiku narrates one sentence per step; Luna narrates less; DeepSeek rarely narrates and works by repeated probing. "Plan" in practice means the order of those first few tool calls.

## 3. How the swarm communicated

- **Volume depends on the model, not on the arm.** 98% of Luna peers read at least one board message (82% before their first edit) and post about 1.7 times each (1,004 posts over 148 tasks). Only 10% of Haiku peers ever see a message, because 92% never post. DeepSeek: 73% see a message, 46% post.
- **Content is status, not coordination.** Luna posts: 52 to 57% say "patched", 51 to 52% mention tests, 24 to 25% give a root cause, 6% warn or split work. Nobody claims a sub-area; the prompt did not ask for it and the board has no mechanism for it.
- **Timing.** Luna's first post lands at a median 4 s (an announcement of intent) and the substantive ones at 30 to 60 s, when peers are already editing; whole runs last a median 54 s. The few Haiku posts come at a median 77 s, after most peers have finished (median run 36 s). DeepSeek's first post is at a median 336 s of a 424 s run.
- **When messages arrive they anchor.** Example (sympy-13091, Luna): all four peers agree the fix is in `Basic.__eq__`/`__ne__` and `Expr` ordering. One peer writes "keeping numeric subclasses untouched to avoid broad changes"; three submit that narrower patch and fail. The one peer that wrote "considering minimal core fix vs broader numeric overrides" and also patched the numeric classes is the only one that passes. The board spread the first confident plan; it did not add a second opinion. This matches the patch overlap numbers: swarm peers' patches overlap more (Luna 0.51 vs 0.44 for independent agents, DeepSeek 0.53 vs 0.48) and there is no gain.

## 4. How the orchestrator worked

- **Workers do research, not patches.** In 479 Haiku worker returns, 475 had an empty patch; Luna 376 of 403; DeepSeek 488 of 547. The lead's delegation prompt (and the lead's own wording, "find the root cause", "write a reproduction") asks for read-only subtasks, so workers return a paragraph.
- **The lead then implements itself** in 98% of Haiku runs, and `apply_worker_patch` is called in 2% of Haiku runs, 20 to 28% of Luna runs and 48% of DeepSeek runs (when a worker did return a patch). So B equals A plus the cost of the research it paid for, with no accuracy gain.
- **Cost of waiting.** Leads spawn workers in the first 7 s, then block in `wait_workers`. Haiku workers finish in a median 17 s (p90 51 s), Luna 31 s, DeepSeek 358 s (p90 1,293 s). 231 of 547 DeepSeek worker results were still `active` when the lead's wait ended, and 21% of DeepSeek leads ended on an empty patch (cap or wall clock). That is the whole reason B is worst on DeepSeek (-5.0, and -8.6 without leak-affected tasks).
- **Brief quality.** Haiku's task texts average 600 characters and cite files and functions from its first grep (the example in `traces_structure.txt`); Luna's average 190 and are generic.

## 5. Why runs fail (Haiku, Luna)

About 32% (Haiku) and 35% (Luna) of single-agent runs apply cleanly and fail the hidden tests; empty patches are 0 to 3%, and no patch failed to apply. Comparing every patch with the gold patch (`why.txt`):

- **Right files, wrong change: 35 to 37% of failures.** Resolve rate when files match: 78 to 80%.
- **A subset of the gold files: 30 to 36% of failures.** The agent fixed one call site and missed a sibling (resolve rate 50 to 55% for this group).
- **Different files entirely: 15 to 18% of failures** (resolve rate 30 to 36%).
- **Too small.** Haiku patches under half the gold size resolve 58%; at 1 to 2x gold size 74%; at 2x or more 78%. Failed Haiku patches have a median of 0.5x the gold's changed lines (resolved: 0.83x). The prompt asks for a "minimal fix", and Haiku follows it.
- **Verified by the wrong oracle.** 87% of failed Haiku runs and 97% of failed Luna runs end with a summary claiming tests pass or the fix is verified. Luna runs a test after editing in 99.6% of its failures. The existing tests do not exercise the missing behavior, and the agent wrote its own reproduction for the case it understood. No arm, team or not, adds an independent check on that.
- **Why teams do not fix this.** Four agents given the same issue and the same prompt tend to make the same mistake: the share of tasks where nobody succeeds is 25 to 29% for both C and D (Haiku) and 25 to 28% (Luna). Best-of-4 is only 6 to 9 points above the mean, and the agreement rule cannot find the one correct patch because the wrong ones agree with each other.

## 6. Why DeepSeek scored higher (and where it did not)

Three separate effects:

1. **Depth of investigation (real).** On the 100 tasks both ran, Haiku fails and DeepSeek solves 21 tasks; the reverse is 7. On those 21, Haiku's patch is 0.46x the gold size, DeepSeek's 1.0x; Haiku uses 10 turns and 1.2 python scripts, DeepSeek 30 turns and 6.1. DeepSeek's resolved patches match gold more closely (changed-line overlap 0.51 vs 0.32 Haiku, 0.29 Luna), and when it edits the gold files it resolves 93% of the time (Haiku 78%, Luna 80%). It runs more turns and scripts, and its patches are as big as the real fix. Haiku stops early and under-fixes.
2. **Internet lookups (real, and a validity flaw).** The containers had open internet. DeepSeek cloned upstream repos and searched commit history in 24 to 30% of runs and displayed at least half of the gold patch in 5 to 12% (lower bound). This inflates its lead by roughly 6 points (14 to 8.6 against Haiku on matched tasks; 27 points on the 30 affected tasks alone). Haiku and Luna showed no gold-patch exposure. The report is corrected accordingly.
3. **It spends more to get there, and it breaks differently.** DeepSeek uses 422k tokens per solo job (Haiku 83k, Luna 162k), takes 358 s at the median (Haiku 38 s), and ends 21% of solo runs on a cap or the wall clock with no patch. Where Haiku solves and DeepSeek fails (7 tasks), 6 are empty patches from the cap. That is why a 4x token budget helps DeepSeek (+6 points, empty patches 14% to 3%) and does nothing for Haiku or Luna, which stop long before the cap.

So "DeepSeek is better" is mostly "DeepSeek keeps working until the patch looks like the real fix", plus an unintended boost from lookups, minus time-outs.

## 7. Harness limitations that matter

- Open internet (above). It should be cut for every arm in a rerun.
- The token cap counts the full prompt on every turn, so it penalizes long-context runs and long agents more than short ones; the A4 arm exists to measure exactly that.
- "Minimal fix" in the base prompt may bias small models toward under-fixing. Not ablated.
- Orchestrator subtask suggestions are read-only; a prompt that asks workers for competing implementations would test a different design. Not run.
- The swarm board has no claim or split mechanism; results describe this untrained, minimal design.
- Hidden tests are not visible to any agent; a variant that gives agents the failing-test names could change which arms help.

## 8. What to run next, cheapest first

1. DeepSeek rerun with the network cut for agent shell commands. A full 500-job rerun costs about $65 and the DeepSeek cap has about $54 left, so run A, A4 and C first (about 300 jobs).
2. Haiku A and A4 with the prompt "fix the root cause, check sibling call sites, match the repo's style" instead of "minimal fix" (under $3).
3. Orchestrator variant where workers must each produce a patch (competing implementations) and the lead picks by running a worker-written test (under $5 on Haiku).
