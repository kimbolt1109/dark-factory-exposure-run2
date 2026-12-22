# Stage 4 requirements ledger

Source: `challenges/exposure/spec/stage-4.md` (changes to stages 1-3). Section references §n are
stage-1's; "Reading the past" is stage-3's. Cover: S = the supplied sample
`stage_4/test_sample.py` touches it (smoke only); N = no supplied check appears to cover it.
The supplied `world_4.py` (`World.moment`, `rebuild`, `covering`, `rows_at`, `risk`, `due`,
`until`, `past`, `audit`, with the `knew` snapshots) is the normative cross-check for exposures
over time, late scans, `known` and accepted risk; where this ledger and that file differ the
spec sentence decides and lead is told. All rows stay open until the verifier's PASS names the
accepted revision. Ledgers of stages 1-3 (stage-1 rows 1-59 and 38a; S2-0..S2-38; S3-0..S3-26)
continue to hold unless a row below changes them.

## Z. Carry-over and mandates

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| S4-0 | "The requirements of stages 1 to 3 continue to apply, with the changes below." | S | The verifier re-runs the stage-1..3 probes against stage-4/, adapted only where a row below changes an answer (advisory record fields, exposure `accepted_until`, `fix_by` by day read, late scans, `known`, weights with acceptances, export format). `stage-1/`, `stage-2/`, `stage-3/` are not touched. | PASS 7e3a946 |
| S4-1 | (Mandate) Judging container 2 CPUs, 3 GiB, no outbound network; own Dockerfile, RUN.md, source inside `stage-4/`; MIT-compatible dependencies only. | N | `stage-4/` = copy of `stage-3/` at the accepted revision 4b9769a0eac30d27a7ebe1369981fab309bd0e66 (without Git metadata), extended; `git diff <accepted> HEAD -- stage-1 stage-2 stage-3` stays empty. | PASS 7e3a946 |
| S4-2 | (Mandate) App quality: "a UI that is coherent, presentation-ready, responsive and clear in the states the stage-2 spec identifies, over code another developer could maintain". | N | While the first revision is verified the builder checks renders of every dashboard state (initial, error, loaded with exposures, loaded with none, ecosystem filter chosen, after refresh) at 390x844 and 1280x800 and the service code against that sentence, and prepares the improvements as ONE separate commit that changes no behaviour, element or text any specification names (S2-30..S2-38 test ids, texts, option order and reading calls stay). The verifier passes that revision like any other (probes, renders against DASHBOARD.md, supplied check). Renders and DASHBOARD.md are updated in that commit. | PASS 46f526e |
| S4-3 | (Mandate) Resource bars stay: every answer < 0.5 s at the data limits (stage-1 §2 volumes incl. 10 requirements per release, now with amendments, late scans, acceptances and `known` reads), import/reset < 5 s, per-request limit 1 s (R-LIMITS). | N | Loaded-host misses are disclosures; a persistent quiet-machine miss at the typical profile is a BLOCK; an answer over 0.5 s at the stated maximum on a quiet machine is a problem. `known` and `as_of` reads must not replay the whole log per request. | PASS 7e3a946 |

## A. Amendments and withdrawals

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| S4-4 | `POST /advisories/{advisory_id}/amendments` (feed) `{"day", "ranges"?, "severity"?}` with at least one of `ranges` and `severity`, each as in §7 -> 200 `{"advisory": {...}}`. From then on the advisory has the new values. | S | `ranges`: 1..10 ranges, each validated as an advisory range (stage-1 row 19, versions of the advisory's ecosystem); `severity` int 0..100 (bool excluded). Neither = 422; extra field = 422; `day` int >= 0. Body fields exactly those. Unknown advisory = 404 not_found (path step). Order: token, caller, path ids, body, repeated key, stale_time, state (withdrawn). | PASS 7e3a946 |
| S4-5 | `POST /advisories/{advisory_id}/withdrawal` (feed) `{"day"}` -> 200 `{"advisory": {...}}`. From then on the advisory exposes nothing. | S | Body exactly `day`. Withdrawing twice = 409 withdrawn. | PASS 7e3a946 |
| S4-6 | Amending, withdrawing or flagging (§7) a withdrawn advisory is `409 withdrawn`. Both take an `Idempotency-Key` as in §12. | S | State error after stale_time; a replay with the same key and body repeats the first answer (also after restart). Idempotency-Key list in the 422 check gains these endpoints and `/acceptances`. | PASS 7e3a946 |
| S4-7 | The advisory record shows its current `ranges` and `severity`, and always carries `amended_day` (day of its last amendment, or `null`) and `withdrawn_day` (or `null`). | S | Everywhere an advisory is shown: `POST /advisories` 201 body (both null), amendment, withdrawal and flag answers, the export. The record stays `published_day`, `exploited_day` as before. Ranges echoed as given. | PASS 7e3a946 |
| S4-8 | An amendment or withdrawal takes effect from its moment (day, acceptance order) on; it is not retroactive for the days before it. | S | The sample: amendment on day 3 gives d1 `opened_day` 3. A deployment whose version stops being covered closes its exposure on the amendment's day; one that becomes covered opens one on that day; closed and covered again = a new exposure (§9). | PASS 7e3a946 |

## E. Exploits found late

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| S4-9 | `POST /advisories/{advisory_id}/exploited` (feed) may carry `since`: integer 0..the flag's `day`; anything else = 422 validation_failed. | S | Bool/float/string/negative/above `day` = 422. Without `since` as §7. | PASS 7e3a946 |
| S4-10 | A `since` earlier than the advisory's `published_day` is `409 before_publication`. The advisory's `exploited_day` becomes `since`; without it the flag's `day`. | S | State step after stale_time; withdrawn is checked before before_publication. The answer shows `exploited_day` = since. A read as of a day >= `since` shows `exploited` true, even for days before the flag's day (as known now). | PASS 7e3a946 |

## T. Exposures over time

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| S4-11 | Requests are ordered by `day`, and requests with the same `day` by the order the service accepted them (a moment = day + acceptance order). | N | The ordering key of every state change is (day, acceptance sequence); a late scan (S4-18) is inserted into this order. | PASS 7e3a946 |
| S4-12 | A deployment runs, at a moment, what its last scan up to that moment reported. | S | Last by (day, sequence). | PASS 7e3a946 |
| S4-13 | An advisory has, at a moment, the `ranges` and `severity` of its last amendment up to that moment, or those it was published with. It covers nothing before its publication or after its withdrawal. | N | Normative: `World.covering`. Publication is a moment too. | PASS 7e3a946 |
| S4-14 | An exposure of a deployment to an advisory runs from the moment rule 2 starts to hold until the moment it stops. Its `opened_day` is the day of its first moment. | S | Normative: `World.moment`. A late scan or an amendment can create an exposure with an `opened_day` before the highest accepted day. | PASS 7e3a946 |
| S4-15 | Rule 5: an exposure's `fix_by` is its `opened_day` plus the days §9 gives for the advisory's `severity` on the day read: the highest accepted `day`, or `as_of`. | S | Severity as of the end of the day read (the last amendment with day <= that day, by `World.severity_on`). So an amendment changes `fix_by` and `overdue` of open exposures from its day on; a read as_of before the amendment still shows the old severity. | PASS 7e3a946 |
| S4-16 | An open exposure is one that holds now. "Reading the past" shows each day as it is known now, including what a late scan received afterwards says about it. | S | `as_of` reads (S3-14..S3-18) answer from the full current knowledge: version, `via`, opened_day, accepted_until, exploited, overdue as of that day. | PASS 7e3a946 |
| S4-17 | `GET /deployments/{deployment_id}?as_of=` shows packages and `last_scan_day` as known now for that day. | N | Packages = the last scan by (day, sequence) with day <= as_of; `last_scan_day` there = highest scan day <= as_of (null when none). Without as_of: current packages = last scan by (day, sequence); `last_scan_day` = highest day among all scans (S4-19). | PASS 7e3a946 |

## L. Late scans

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| S4-18 | A scan's `day` may be up to 14 lower than the highest accepted `day`. Any lower is `409 stale_time`. Every other request keeps §3's rule. | S | Check order unchanged: stale_time after the repeated-key check. Exactly 14 lower is accepted, 15 lower refused. A late scan does not lower the highest accepted day and does not raise it. Every other request below the highest accepted day = 409 stale_time as before. After a stage-3 import the late window is cut at the imported highest day (S4-33). | PASS 7e3a946 |
| S4-19 | A scan with a lower `day` than another scan of the same deployment changes what that deployment runs only until the later scan. `last_scan_day` is the highest `day` among the deployment's scans. | S | Scans of equal day: the later accepted wins. Exposures of the deployment are re-derived over all moments (S4-11..S4-14); the sample: d1's scan dated 6 arriving on day 20 gives opened_day 6, fix_by 96. The record's `packages` stay those of the last scan by (day, sequence). | PASS 7e3a946 |

## K. Reading what was known

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| S4-20 | `GET /exposures` and `GET /summary` also accept `known` together with `as_of`: a day from `as_of` up to the highest accepted `day`. Anything else, or `known` without `as_of`, is `422 validation_failed`, checked after `as_of`. | N | Query check order on GET /exposures: `deployment_id` (404), `limit`, `after`, `ecosystem`, `as_of`, then `known`. Same integer grammar as `as_of`. Repeated or empty `known` = 422. | PASS 7e3a946 |
| S4-21 | With `known`, the response shows day `as_of` as the service knew it at the end of day `known`: as if the only requests made were those it accepted before it first accepted a request with a `day` greater than `known`. | N | Normative: `world_4.audit` with `World.knew`. Cut by acceptance order: the log prefix before the first accepted request with day > known; a later-accepted late scan (even with day <= known) is NOT in it. Applies to advisories, amendments, withdrawals, flags (with `since`), scans, releases, changes, acceptances alike; a flag with `since` accepted after the cutoff is not known. Summary `day` = as_of, weights on as_of with what was known. | PASS 7e3a946 |
| S4-22 | `known` reads and `as_of` reads must survive restart and export/import. | N | The acceptance log is durable in order; the export carries it. | PASS 7e3a946 |

## C. Accepted risk

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| S4-23 | `POST /acceptances` (team own deployments, ops) `{deployment_id, advisory_id, until, day}` -> 201 `{"acceptance": {deployment_id, advisory_id, "from": day, "until"}}`. `until` is a day, at least `day`. | S | Body exactly those four fields; ids follow the id grammar; `until` int >= `day` else 422; `day` int >= 0. A feed or scanner caller = 403. | PASS 7e3a946 |
| S4-24 | An unknown deployment, or another team's to a team, is `404 not_found`. | N | R-ORDER4: as for `POST /freezes` (R-ORDER2) the unknown/foreign deployment is a state step: 404 after stale_time (a team caller never learns a foreign deployment exists: 404 as the own-unknown case). | PASS 7e3a946 |
| S4-25 | An advisory to which the deployment has no open exposure, including an unknown one, is `409 not_exposed`. An acceptance is idempotent as in §12. | N | "Open" = an exposure that holds now (S4-16) at request time. After stale_time and the 404. A withdrawn advisory has no open exposure = not_exposed. Same key + body repeats the first answer. | PASS 7e3a946 |
| S4-26 | An exposure is accepted on a day when an acceptance of its deployment and advisory has `from` at most that day and `until` at least that day. Every exposure record carries `accepted_until`: the highest `until` among the acceptances covering the day read, or `null`. | S | Normative: `World.until`, `rows_at`. Acceptances are per (deployment, advisory) pair, any number, overlapping allowed; they apply to whatever exposure of the pair is open on the covered days; they are read as of `as_of` (from <= as_of <= until). An accepted exposure stays in the listing. | PASS 7e3a946 |
| S4-27 | On a day it is accepted, an exposure is not `overdue` and its weight (§11) is 0. | S | `overdue` = day > fix_by AND not accepted. Summary: `open_exposures` counts accepted exposures, `overdue` excludes them, `exploited_open` counts them (exploited is independent), `risk` weight 0 (normative `World.risk`). | PASS 7e3a946 |
| S4-28 | Rule 4 does not count an exposure accepted on the plan's day. | N | Neither as a reason to leave slots unused (stage-3 rule 4 text as `world_3.closing`) nor in the ranking: an accepted exposure on the plan's day is never a candidate. | PASS 7e3a946 |

## F. Upgrades that fail

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| S4-29 | A team may fail to carry out an upgrade of a plan. The deployment then runs what it ran before, and the scanner reports a change only when there is one (§8). | S | The service changes nothing for a plan (stage-1 row 48); a scan with unchanged packages updates only the scan record and `last_scan_day`, opens/closes nothing and does not change `via`. Late reports and failed upgrades occur in `world_4` plays; the audit decides. | PASS 7e3a946 |

## U. Upgrades from stage 3

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| S4-30 | `POST /_test/import` also accepts a document exported by the stage-3 service. Its advisories were never amended or withdrawn, there are no acceptances, and the quarter continues from where the export left it. | N | The stage-3 export (`GET /_test/export` of stage-3 at 4b9769a / HEAD d38304c) imports: advisories get `amended_day: null`, `withdrawn_day: null`; `requires`, `via`, as_of history, stored responses preserved. Stage-1 and stage-2 documents keep importing. Success 204, < 5 s at the limits. | PASS 7e3a946 |
| S4-31 | A response completed before the export is repeated exactly as it was. | N | As S3-21: stored responses replayed as the same JSON on the same key+body, their old shape (no `amended_day`, no `accepted_until`) is not recomputed. | PASS 7e3a946 |
| S4-32 | After such an import, a scan dated before the highest `day` the document records is `409 stale_time`, and `known` must also be at least that day; earlier is `422 validation_failed`. | N | The floor is the document's highest accepted day: it replaces the 14-day window for scans (a scan with day below the floor = 409 even when within 14 days of the highest day) and bounds `known` below (`as_of` keeps its own S3-22 floor). A stage-4 export imported again keeps the full log: no floor, the same answers as before. | PASS 7e3a946 |

## P. Starting policy

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| S4-33 | The policy of stage 3 applies, with every open exposure accepted on the plan's day left off the list. | S | R-DEFAULT4: the stage-4 default planner for the first revision is `reference` (stage-3 reference policy + acceptance filter; S3-12 exactly); stage 3's `net` (4b9769a) is carried over selectable as `PLANNER_STRATEGY=net` only if the builder ports it with acceptance handling; adoption of any other strategy as default only through an objective round. The fallback is always `reference`. | PASS 7e3a946 |
| S4-34 | Every plan satisfies rules 1-4 as changed (the audit of `world_4.audit`: frozen deployments, yanked releases, requirements, slots, windows, accepted exposures). | S | Includes plans on days with late scans and amendments in the log. | PASS 7e3a946 |

## Rulings

- **R-DEFAULT4**: see S4-33.
- **R-ORDER4**: R-ORDER/R-ORDER2/R-ORDER3 hold; new 422s (`amendments`, `withdrawal`, `since`, `known`, `acceptances`) sit in body/query validation; amendment/withdrawal/flag: unknown advisory 404 (path step), then stale_time, then withdrawn, then before_publication; acceptance: stale_time, then unknown/foreign deployment 404, then not_exposed 409.
- **R-HIST4**: the service keeps the accepted-request log in acceptance order with each request's day (needed for `known`) and derives per-day knowledge by moment (day, sequence); a snapshot or versioned structure is the implementer's choice but reads must meet S4-3 and survive restart/export-import.
- **R-FOLDER4**: `stage-4/` = copy of `stage-3/` (4b9769a0eac30d27a7ebe1369981fab309bd0e66) without Git metadata, extended.
- **R-TIME4**: the stage and its objective rounds end at 22:00 by the machine `date`; a verified revision is accepted at every point; at 22:00 whatever is open closes, the last accepted revision stays, and lead posts the final report for all four stages.

R-ORDER4a (ruled 15:5x by date): on a flag the state steps run: withdrawn (409), then already_exploited (409), then before_publication (409, only for since); the spec names no order between the latter two, existing stage-1 errors keep precedence over the new one.

R-ACCEPT4a (18:38 by date): verifier VERDICT PASS 7e3a946964e7d6f75bdff9cc091df078651a4c33 (commit 4939119) -> rows S4-0..S4-34 PASS except S4-2, which stays open until the separate quality commit passes. Disclosure carried: import of the stage-4 export at the maximum 1.9-3.4 s best repeats, up to 6.6-12.3 s adversarial under full outside load (limit bar 5 s); POST /plans 1000 slots adversarial 0.46-0.87 s best repeats, same order as the accepted stage-3 image.

R-DEFAULT4a (20:44 by date): objective round 1 candidate 92fa269e5cca7106be7cba7f1d57f6ffd17155dc (default planner `net`) adopted (net lower loss on 8 of 8 measured seeds, audits pass, determinism identical) and PASSed by the verifier (commit 2cad5fb). The default planner of stage-4 is now `net`; `PLANNER_STRATEGY=reference` selects the exact starting policy (S4-33/S3-12 rows hold with it), and is the fallback above 40,000 open exposures or 80,000 operations. Rows asserting the starting policy exact choices (stage-1 rows 18/48/49/58, S2-8/16/19, S3-12) hold under PLANNER_STRATEGY=reference, as in stage 3.

R-ACCEPT4b (21:30 by date): verifier VERDICT PASS a6afc2ecb55c1482c49739a16f73e087d6bb5484 (REVISION 4, pure move app/history.py plus docstrings, S4-2 code half). Final accepted revision of stage 4: a6afc2ecb55c1482c49739a16f73e087d6bb5484 (default planner net, PLANNER_STRATEGY=reference selectable). All rows S4-0..S4-34 PASS (S4-33 as amended by R-DEFAULT4a).
