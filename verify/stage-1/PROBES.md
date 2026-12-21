# Stage 1 probe list (verifier)

One probe per ledger row, written from the row text and the specification sentence before the service folder was opened.
Files: `probes.py` (rows), `lib.py` (client + independent spec model), `heavy.py` (row 12 volume run, profiles typical and adversarial),
`static.py` (row 9 folder checks), `contam.py` (search for names/constants copied from supplied test material), `run_stage.py` (fresh clone, build, start with 2 CPUs/3 GiB/no network, heavy runs, kill/restart phases, all rows).

| Row | Probe | What it checks |
|---|---|---|
| 1 | `p1` | a scan alone changes what runs; latest scan wins |
| 2 | `p2` | exposed exactly while the package runs at a version inside a range |
| 3 | `p3` | plan only eligible deployments/packages/versions, within slots, one per pair |
| 4 | `p4` | a plan is full or no further upgrade would close an exposure |
| 5 | `p5` | fix-by is set at opening and never changes |
| 6 | `p6` | days are integers: booleans/floats/strings refused; arithmetic exact |
| 7 | `p7` | no endpoint creates teams or deployments |
| 8 | `p8` | concurrent requests are linearizable; retries safe |
| 9 | `p9` | Dockerfile and RUN.md present; build+start documented; no credentials |
| 10 | `p10` | GET /health 200 without credentials once ready |
| 11 | `p11` | 50 requests in flight succeed within the time bar |
| 12 | `p12` | row 12 is the volume run (heavy.py); here only the small-bar check |
| 13 | `p13` | state survives a restart / kill: use phases pre/post, killpre/killpost (orchestrator) |
| 14 | `p14` | every state-changing request carries an integer day >= 0 |
| 15 | `p15` | stale day is 409 stale_time and changes nothing; equal day accepted |
| 16 | `p16` | highest accepted day rises only with 200/201; reset sets 0 |
| 17 | `p17` | day d is in windows when d mod 7 is listed |
| 18 | `p18` | version grammar and numeric comparison |
| 19 | `p19` | range semantics and validation |
| 20 | `p20` | name/id patterns; string ordering code point by code point |
| 21 | `p21` | error envelope; malformed bodies are 422 validation_failed |
| 22 | `p22` | a field that is not named for the object is 422, nested and top level |
| 23 | `p23` | unknown path ids and routes are 404 not_found |
| 24 | `p24` | check order: token, caller, path, body, key, stale, state |
| 25 | `p25` | reset: validation, replaces all state, 204 |
| 26 | `p26` | missing/unknown/malformed token is 401; health and _test open |
| 27 | `p27` | role/permission matrix: 403 forbidden |
| 28 | `p28` | another team's deployment is 404 not 403 (path and `deployment_id` query) |
| 29 | `p29` | POST /tokens: roles, validation, token_taken, replacement |
| 30 | `p30` | POST /releases answer and feed-only |
| 31 | `p31` | a package exists once released; duplicate release is 409 already_released after stale_time |
| 32 | `p32` | POST /advisories answer, bounds, echo |
| 33 | `p33` | duplicate advisory id is 409 already_exists after stale_time |
| 34 | `p34` | exploited: 200 with exploited_day, then 409 already_exploited |
| 35 | `p35` | GET /advisories/{id} ops only |
| 36 | `p36` | scan: replaces everything, empty list runs nothing, entries exact |
| 37 | `p37` | duplicate package in scan 422 (before 409); unknown release 409; atomic |
| 38 | `p38` | GET /deployments/{id}: record, package order, windows order, last_scan_day |
| 38a | `p38a` | POST /deployments/{id}/changes |
| 39 | `p39` | change takes effect from its day in record, weights and plans; fix-by not moved |
| 40 | `p40` | exposure opening/closing/re-opening |
| 41 | `p41` | exposure record fields and types |
| 42 | `p42` | fix_by offsets by severity band |
| 43 | `p43` | exploited flag and overdue computed against the highest accepted day |
| 44 | `p44` | GET /exposures: order, team scoping, ops sees all |
| 45 | `p45` | exposures query: deployment_id, limit, after, validation order |
| 46 | `p46` | POST /plans: shape, slots bounds, ops only |
| 47 | `p47` | one plan per day: 409 already_planned after stale_time |
| 48 | `p48` | plan changes nothing a deployment runs; plan day raises highest day; closing version |
| 49 | `p49` | reference policy: ranking, ties, oldest closing version, order of upgrades |
| 50 | `p50` | weight formula, exact integers, boundaries of exploited/overdue |
| 51 | `p51` | GET /summary as of the highest accepted day |
| 52 | `p52` | loss: same inputs same outputs; loss not above the reference policy |
| 53 | `p53` | Idempotency-Key required, 1-200 chars, on the seven POST endpoints only |
| 54 | `p54` | keys are scoped to the caller, kept across token changes |
| 55 | `p55` | replay returns the first response; refusals recorded; early refusals not recorded |
| 56 | `p56` | same key with another body or path is 409 idempotency_key_reuse |
| 57 | `p57` | repeat recognised before stale_time, and after a restart |
| 58 | `p58` | export/import round trip restores everything |
| 59 | `p59` | import of a document the service did not produce: 422, nothing changes |

Rows 12 and 13 are measured by `heavy.py` and the kill/restart phases (`--phase pre|post|killpre|killpost|wait`) that `run_stage.py` drives; their rows read those results.
Row 9 also needs a clean `docker build`, and row 11 a licence reading of the declared dependencies (`static.py` prints the dependency files).
Model-based rows (3, 4, 40, 49, 50, 52, 58) replay seeded random worlds on the service and on an independent model of sections 1, 3, 8-11 and 14 and compare every plan, exposure list, deployment record and summary.
Credentials in probes are short letter-only placeholders and are scrubbed from output.
