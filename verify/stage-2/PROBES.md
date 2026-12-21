# Stage 2 probe list (written from the specification sentences before `stage-2/` was opened)

One probe per ledger row in `probes2.py` (S2-0 .. S2-38, plus S2-5a, S2-26a). Supporting files:

| file | role |
|---|---|
| `vers.py`, `selftest_vers.py`, `vtables.py` | my own comparator for the four version orders, written from the spec text, with tricky pairs and grammar tables (checked against each other) |
| `lib2.py` | ecosystem-aware wrappers, `Model2` (independent model: ecosystems, yanks, freezes, slot-aware reference policy S2-19, rules 3/4 invariants), `run_random2` (random four-ecosystem worlds, exact/invariant/state comparisons) |
| `probes2.py` | the probe per row; restart phases `pre post killpre killpost` for stage 2 |
| `heavy2.py` | volume at the data limits: 4 ecosystems x 25 packages, 30 versions each (up to 64 characters), 600 advisories of 10 ranges, 300 deployments x 30 packages (about 180,000 open exposures), yanks and freezes at volume, plans of 1000 slots against the model, export/import, `/dashboard` timing |
| `upgrade2.py` | S2-27..S2-29: the accepted stage-1 image (4661317) is driven (releases, advisories, scans, plans carried out, exploited flag, refused requests with keys, token, export), its export is imported into stage 2, every GET is compared (ecosystem "plain" removed), every stored key is replayed byte for byte, the world is continued against the model, damaged documents are refused |
| `dash2.py` | S2-30..S2-38 in headless Chrome (playwright) on a published port: test ids, error states, 50-row cap, filter, refresh, no other origin, phone 390x844 and desktop 1280x800 screenshots of six states into `shots/`, horizontal scroll check |
| `run_stage2.py` | one run: fresh clone, stage-1 folder identical to 4661317, build, static, no-network container, volume, restart/kill phases, stage-1 probes re-run with `--strip-plain`, upgrade, dashboard, stage-2 rows, published-port check |

Bars: every answer < 0.5 s (half of the 1 s limit), reset/import < 5 s, `GET /dashboard` < 0.5 s.
The supplied stage check (`harness run --stage 2 --mode isolated`), the repository check and the contamination search are run by hand per revision.
