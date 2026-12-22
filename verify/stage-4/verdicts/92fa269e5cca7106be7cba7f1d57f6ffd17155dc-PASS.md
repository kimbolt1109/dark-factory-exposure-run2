# VERDICT PASS 92fa269e5cca7106be7cba7f1d57f6ffd17155dc (CANDIDATE 1: net as the default planner, stage 4)

Verifier, machine `date` 19:40-20:46 on 2026-12-22. Fresh clone at the named hash (HEAD checked), image `exposure-s4:92fa269e`, container 2 CPUs, 3 GiB, no network.

## Checked
- `git diff 46f526e 92fa269 -- stage-4`: RUN.md, app/config.py (`DEFAULT_STRATEGY = "net"`), app/planner/__init__.py (docstring), tests/test_stage4.py. Stage-1/2/3 diffs against 4661317 / 80e3225 / 4b9769a: empty. Static check clean; contamination search unchanged (nothing copied).
- Supplied check isolated (`/mnt/c/bw/checks/v4-run4`, clean clone, default planner): stages 1, 2, 3, 4 pass. Repository check: exactly 3 problems (README.md, FACTORY.md, room.json).
- Run A, default planner (net), probe mode "candidate" (rules 1-4 audited, exact starting policy row off): stage-4 functional rows S4-4..S4-34 all PASS (S4-28, S4-33, S4-34 included: accepted exposures left off, rules 1-4 hold in random worlds with amendments, late scans, acceptances, requirements, yanks, freezes); restart/kill phases, upgrade rows from the stage-1/2/3 images, stage-3 rows S3-13 (audit) and the rest PASS. The only rows that differ are the ones that assert the starting policy's exact choices: stage-1 rows 18, 48, 49, 58, stage-2 rows S2-8, S2-16, S2-19, stage-3 row S3-12 (oldest version, order, slot sharing choices); each failing assertion is a policy choice (which closing version, which order), none a rule violation.
- Run B, `PLANNER_STRATEGY=reference` (exact policy): every row of stages 1-4 PASS except the volume rows I did not run in this part. So the accepted reference stays selectable and exact.
- Dashboard unchanged.

## Volume
- Net hands the plan to the reference past 40,000 open exposures or its 80,000-operation bound, so the stated-maximum profiles (53k and 178k open exposures) take the reference path: timings follow 46f526e / 7e3a946.
- Worst case for net itself (adversarial, 37k open exposures, just under the bound; 600 → 125 advisories), net default and reference loaded at the same moment, 1 CPU each, host load 93-99 %: `POST /plans` 1000 slots with amendments+acceptances+late scans in the log 0.49-1.12 s (net) against 0.40-0.90 s (reference); requirements plan 0.43-0.73 s against 0.42-0.82 s. Same order under identical load.
- Plain repeats of the stage-4 volume run (default planner) were all taken at host load 100 % from outside processes (my containers about 10 %): import 3.1-12.8 s adversarial, plans up to 3.4 s, known reads 0.11-0.73 s. They do not measure the candidate; best repeat of each: known summary 0.115 s, 50 in flight typical 0.30 s, plan 0.65 s adversarial. The import replay cost is the disclosure already carried for 7e3a946.

## Not covered here
- Determinism and loss gain of net versus the reference are metrics' measurement (2-seed spot check from this exact hash with no environment variable); this verdict says the revision is correct and passes the probes, not that net is better.
