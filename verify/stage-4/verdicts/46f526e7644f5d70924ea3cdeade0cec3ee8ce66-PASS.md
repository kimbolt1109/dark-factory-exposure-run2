# VERDICT PASS 46f526e7644f5d70924ea3cdeade0cec3ee8ce66 (stage 4, revision 3, S4-2 app-quality commit)

Verifier, machine `date` 18:40-19:24 on 2026-12-22. Fresh clone at the named hash (HEAD checked), image `exposure-s4:46f526e7`, container 2 CPUs, 3 GiB, no network. Two full orchestrated runs (18:39 and 18:57).

## Checked
- `git diff 7e3a946 46f526e -- stage-4`: stage-4/DASHBOARD.md (8 lines) and stage-4/app/model.py (unused `weight()` and `Dep.via` removed; no caller left, grep clean). Stage-1/2/3 diffs against 4661317 / 80e3225 / 4b9769a: empty. Static check clean; contamination search: the same 30 generic hits as for 7e3a946, nothing copied.
- Supplied check isolated (`/mnt/c/bw/checks/v4-run3`, clean clone): stages 1, 2, 3, 4 pass. Repository check: exactly 3 problems (README.md, FACTORY.md, room.json).
- All probes S4-4..S4-34, the restart/kill phases, upgrade rows from the stage-1, stage-2, stage-3 images and the stage-1/2/3 rows: PASS on the second run. In the first run (host saturated by outside plays) S2-1, S2-2, S2-4, S2-6 and S4-34 missed the 0.5 s bar on tiny requests only (a 0.5-2.0 s POST /yanks in a 4-deployment world); they pass when re-run.
- Dashboard: states initial, error, loaded, none, ecosystem filter, after refresh at 390x844 and 1280x800 read against DASHBOARD.md; page unchanged (app/dashboard.py untouched; 12 of 18 screenshots byte-identical to the ones of 7e3a946, the other 6 (loaded and after-refresh at phone width, four desktop files) read as the same page, same dimensions); no element, text or id changed. Behaviour identical to 7e3a946.

## Disclosures
- Volume timings at the maximum were taken with the host at 74-100 % CPU from outside processes (my containers 10 % each; the stage-1 and stage-2 volume runs were 2-4 times slower than in earlier runs), so they do not measure this revision: import of the stage-4 export 7.2 s typical / 7.6 s adversarial, plans up to 1.0 s adversarial, 3.0 s plan right after the import. Known/as_of read timings (the S4-3 items of c8281c36) stayed under 0.5 s even then. The revision removes dead code only; the timing figures of 7e3a946 stand (best repeats: import 1.2-3.4 s, plan 0.46-0.87 s).
