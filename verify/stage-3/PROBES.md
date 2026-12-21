# Verifier probe list, stage 3 (written from ledger/stage-3.md and the spec text before any stage-3 code was read)

Files (all under `verify/stage-3/`, outside the service folders):
- `lib3.py` independent model: requires, via (checked against `world_3.tops`), rule 3 (`world_3.World.broken`), rule 4 (`World.closing`, exhaustive for the fewest-upgrades set step), the stage-3 starting policy (two readings of "walk again": whole pass or restart), reads of the past by replaying the event log (`world_3.past`).
- `selftest3.py` compares the model with the supplied `world_3` (3000 random cases: via, broken, closing) - no service involved. Result: 0 differences.
- `scn3.py` scenario helper (service + model in step) and the random worlds with requirements/bundles; `probes3.py` one probe per row S3-0..S3-26; `heavy3.py` volume; `upgrade3.py` upgrade path from the accepted stage-2 and stage-1 images; `run_stage3.py` orchestrator; `contam3.py` contamination search.
- `fakesvc.py`/`fakerun.py` an in-process stand-in built from the model, used only to debug the probes (it proves nothing about a service).
- Stage-1/stage-2 probe files gained: `PROBE_STRIP_S3=1` (ignore `via`, empty `requires`) and `PROBE_WALK_AGAIN=1` (stage-3 policy: walk again) so that they run unchanged against stage-3.

| Row | Probe (what is sent, what is expected) |
|---|---|
| S3-0 | stage-1 and stage-2 probe suites re-run against stage-3 (S2-27..29 replaced by S3-20..23); `stage-1/` and `stage-2/` byte-identical to 4661317 / 80e3225 |
| S3-1 | absent/[]/1/10 requirements 201 with echo; 11, non-list, null, bad entries, extra fields, bad ranges/packages/versions 422; every ecosystem; 422 before 409; feed-only |
| S3-2 | own package, same package twice (adjacent or not) 422 in every ecosystem, also on an already released version |
| S3-3 | ghost package and unreleased bounds accepted |
| S3-4 | `requires` always shown, echo order/spelling, replay by key identical, other requires 409 idempotency_key_reuse, same version 409 already_released, survives export/import |
| S3-5 | via from the release of the run version (spelled variant), listing counts when the range does not hold |
| S3-6 | holds = running and inside [introduced, fixed): plan scenarios (sample, ghost requirement, bounds table) |
| S3-7 | 11 topologies: chain, shared base, diamond, cycle under a top, pure cycle, tails, non-running requirement ignored, package order |
| S3-8 | per ecosystem, per deployment, recomputed after scans, chain of 30 |
| S3-9 | order, paging (limits 1/2/7/500), ecosystem and deployment filters, team scoping, fields with via; random worlds |
| S3-10 | rule 3 third sentence: spec example set, already-broken unmoved pair, new version's requirement holds, requirement on upgraded package |
| S3-11 | rule 4: spec example at 0..5 slots, no window, frozen, chain of four, slot sharing, plain per-upgrade slots |
| S3-12 | starting policy: walk again, oldest allowed version, ranking, set step fewest upgrades, bundle; exact comparison (either reading of "walk again") |
| S3-13 | 24 random worlds with requirements/bundles/yanks/freezes/windows: every plan checked for rules 1-4 and compared with the policy; reads compared with the model |
| S3-14 | as_of grammar, bound, repeated, after reset, refused requests do not raise the day, check order |
| S3-15 | story (releases, advisories, scans, changes, exploit, yank, freeze): every as_of equals the model; literal checks of via/version/exploited/overdue; filters, team scoping |
| S3-16 | summary as_of day, counts, risk with criticality of that day |
| S3-17 | deployment as_of grammar, 404 before 422, 401 first, team own/foreign |
| S3-18 | deployment as_of contents: criticality/windows then, packages of the latest scan, last_scan_day null/[] before the first scan |
| S3-19 | restart and kill phases (pre/post, killpre/killpost): history reads identical, acknowledged writes and keys survive |
| S3-20..23 | upgrade drive on the accepted stage-2 image (and stage-1 image) then check on stage-3: import 204, via=[package], ecosystems/yanks/freezes kept, replay bytes identical, floor 422, later changes, tokens, stale_time, plan day, round trip keeps full history |
| S3-24 | volume: 300 deployments x 30 packages, 3000 releases x up to 10 requirements, 600 advisories x 10 ranges, ~180k open exposures: every answer incl. as_of reads < 0.5 s, import/reset < 5 s; three repeats with load noted |
| S3-25 | Dockerfile, RUN.md, no .git/agent files, stage-1/stage-2 unchanged, static check, contamination search |
| S3-26 | dashboard rows S2-30..38 against stage-3 at 390x844 and 1280x800 with screenshots |
