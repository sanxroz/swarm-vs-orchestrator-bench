# Status

Phase: P0 not started. No agent has run and no money has been spent.

## Proven
- A SWE-bench image runs on Cloudflare Containers (x86_64, Python 3.11.5).
- Copying images with `skopeo` works.

## Not proven, so P0 tests these first
1. How long a container can live. Runs are capped at 30 minutes until this is known.
2. A container can reach the model-proxy Worker. The whole design depends on it.
3. Gold patches pass inside the containers.
4. How Workers AI usage is billed on this account.
5. A usable fresh task set (Set 2) exists.
