# Stage 3 requirements ledger

Source: `challenges/exposure/spec/stage-3.md` (changes to stages 1 and 2). Section references §n
are stage-1's; named sections ("Versions") are stage-2's. Cover: S = the supplied sample
`stage_3/test_sample.py` touches it (smoke only); N = no supplied check appears to cover it.
The supplied `world_3.py` (`World.broken`, `World.closing`, `tops`, `past`, `audit`) is the
normative cross-check for rules 3 and 4, `via` and reads of the past; where this ledger and
that file differ, the spec sentence decides and lead is told. Status stays open until the
verifier's PASS names the accepted revision. Ledgers of stage 1 (rows 1-59, 38a) and stage 2
(S2-0..S2-38) continue to hold unless a row below changes them.

## Z. Carry-over

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| S3-0 | "The stage-1 and stage-2 requirements continue to apply, with the changes below." | S | The verifier re-runs the stage-1 and stage-2 probes against stage-3/, adapted only where a row below changes an answer (release record gains `requires`, exposures gain `via`, rules 3/4, the export format). `stage-1/` and `stage-2/` are not touched. Dashboard (S2-30..S2-38) is unchanged and must still work. | open |

## R. Requirements of a release

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| S3-1 | A release may carry `"requires"`: a list of up to 10 requirements, each naming another package of the same ecosystem and a range of its versions: `{"package": name, "range": {"introduced": v|null, "fixed": v|null}}`. | S | Absent = `[]`. Not a list, `null`, more than 10 entries, an entry that is not an object, or an entry field other than `package` and `range` = 422. `package` follows the release package-name grammar. `range` is validated exactly as an advisory range (stage-1 row 19, versions of the release's ecosystem, both keys required, extras 422). Both-null range allowed (every version). Applies to releases of every ecosystem, `plain` included. | open |
| S3-2 | "A requirement names a package other than the release's own, at most once per release." | N | Own package = 422; the same package twice = 422 (compared as names in the release's ecosystem). Not a state error: step 4 (body). | open |
| S3-3 | "The package it names need not have a release yet." | S | No existence check on the named package or on the range bounds being released versions. | open |
| S3-4 | "The release record always shows `requires`, `[]` when there is none." | S | `POST /releases` 201 body, the export, and every place a release is shown carry `requires`; entries echoed as given (bounds as written, `package` and `range` only), in the order given. A release replayed by Idempotency-Key repeats the first response byte for byte (same parsed JSON); a replay with different `requires` = 409 idempotency_key_reuse. Releasing an already released package+version (same version) is still 409 already_released whatever `requires` says. | open |
| S3-5 | A package requires another on a deployment when the release of the version the deployment runs lists it. | N | "The release of the version": the release whose version is the same version (equal order key, S2-7) as the one the deployment runs, in the package's ecosystem. A version without a release (or an unreleased scan version) requires nothing. Listing counts even when the range does not hold. | open |
| S3-6 | The requirement holds when the deployment runs the required package at a version inside the requirement's range. | N | Inside as §3 in the ecosystem's order. Not running the required package = does not hold. | open |

## V. `via`

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| S3-7 | A package a deployment runs is top-level when no other package the deployment runs requires it. | S | Only packages the deployment runs count on both sides. Requirements listed by releases of packages the deployment runs, naming a package it also runs, count whether or not they hold. A requirement on a package the deployment does not run changes nothing. A package that is required only by itself cannot happen (S3-2). | open |
| S3-8 | Every exposure gains `via`: the top-level packages from which the exposure's package can be reached by following requirements between packages the deployment runs, including the package itself when it is top-level; names by package name in package order, no repeats; empty when no top-level package reaches it. | S | Follow requirement edges transitively (as `world_3.tops`). Cycles (a requires b, b requires a) are legal: a package in a cycle is required by another, so it is not top-level; a package reachable only from such a cycle has `via: []`. Names are plain package names (the ecosystem is implied: requirements stay in one ecosystem); order = package-name string order. `via` is on every exposure shown: `GET /exposures` (also with `as_of`, S3-14) and wherever exposures are shown/exported. It is recomputed whenever the deployment's packages change or a release adds requirements (a release that lists requires for a version already running changes `via` of the deployment's exposures from then on). | open |
| S3-9 | `via` and the exposures' other fields keep the stage-1/2 ordering and paging. | N | Order `deployment_id`, then `advisory_id`; `after` unchanged; `ecosystem`, `deployment_id` filters unchanged. | open |

## P. Plans

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| S3-10 | Rule 3 third sentence: after a deployment's upgrades in a plan are carried out together, every requirement of an upgraded package holds, and so does every requirement on an upgraded package. | S | Normative: `world_3.World.broken`. On one deployment's combined upgrade set, over the resulting running set: for every running package P at its resulting version with a requirement R on D, if P or D was upgraded, R must hold (S3-6; D must be running at a version inside R's range). Requirements between two packages that did not move are not checked (they may already be broken). Upgrades of one deployment on one day are carried out at the same time (spec sentence); the check is on the set, not one upgrade at a time. The plan's other rules (window, freeze, yank, newer-than-running, released, slot count with S2-16 sharing) continue. | open |
| S3-11 | Rule 4 replaced: a plan's upgrades take fewer than `slots` slots only when no set of upgrades of one deployment, which rule 3 allows to be added to the plan together, would close an open exposure. | S | Normative: `world_3.World.closing`: the candidate set is added to the plan's upgrades so far; the combination must satisfy rule 3 and its slot cost (S2-16: non-plain package+version share a slot; plain upgrade takes its own slot) must fit `slots`; a deployment not in a window that day, or frozen (S2-18), contributes no set. A requirement left broken is mended by moving the required package into its range or the requiring package to a newer release; each package at most once. Example in the spec (libz/api/worker, three slots) = one plan of three upgrades. | open |
| S3-12 | Starting policy (§14 with one change): an upgrade is added only when rule 3 allows it to be added to the plan; the version it moves to is the oldest that closes the exposure and that rule 3 allows; an exposure no such version closes is passed over. After a walk adds an upgrade walk the list again. When a walk adds nothing take the first exposure on the list that a set of upgrades of its deployment, which rule 3 allows to be added to the plan together, would close; add such a set with the fewest upgrades and walk again; stop when none. | S | The reference strategy (`reference`, the fallback) implements this exactly: single upgrades checked with rule 3 against the plan's existing upgrades (including the deployment's earlier ones that day); then the set step. "Fewest upgrades" = fewest upgrade entries; ties: fewest slots, then the first found when trying closing versions oldest first and, per broken requirement, the required package's versions oldest first before the requirer's newer releases (order of `world_3.World.closing`). Ruling R-DEFAULT3: stage-3 default planner is `reference` until lead says otherwise in the objective rounds. | open |
| S3-13 | Every plan satisfies rules 1-4 as changed (the audit of `world_3.audit` / `world_3.World`). | S | Includes: no upgrade of a frozen deployment, no yanked release, upgrades only to released newer versions, plan size <= slots, deterministic plan content for equal inputs. | open |

## T. Reading the past

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| S3-14 | `GET /exposures` and `GET /summary` accept `as_of`: a day, an integer from 0 to the highest accepted `day`; anything else = 422 validation_failed, checked after `limit` and `after`. | S | Same integer grammar as `limit` (base-10, no sign/fraction/spaces). Order of query checks on `GET /exposures`: `deployment_id` (404), `limit`, `after`, `ecosystem`, then `as_of` (all 422 the same code). On `GET /summary` only `as_of`. "Highest accepted day" = stage-1 row 16 (rises only on 200/201; reset sets 0). After a reset with nothing accepted the highest accepted day is 0, so `as_of=0` is valid and 1 is 422. Empty string = 422. A repeated `as_of` parameter = 422. | open |
| S3-15 | With `as_of`, the response shows the fleet at the end of that day after every request whose `day` was at most `as_of`, and nothing later: exposures open at the end of that day with the `version` and `via` they had then; `exploited` is `exploited_day` <= as_of; `overdue` is as_of > fix_by. | S | Releases (incl. `requires`), advisories (published by then), scans, changes and exploited marks are as known at the end of `as_of`. A release published after `as_of` requires nothing as of `as_of` (S3-5 on the state then). Yanks and freezes change no exposure. Every other query parameter of `GET /exposures` (`deployment_id`, `ecosystem`, `limit`, `after`) applies as without `as_of`. Order and cursor as S3-9. Normative: `world_3.past`. | open |
| S3-16 | The summary's `day` is `as_of`, and its counts and `risk` are worked out from those exposures with weights on that day (§11). | S | `open_exposures`, `overdue`, `exploited_open`, `risk` from the same exposures; weights use the criticality in effect at the end of that day (S3-18) and the day `as_of`. | open |
| S3-17 | `GET /deployments/{deployment_id}` accepts `as_of`, same rule. | N | Same grammar and bound; path ids (404, team own) before the query. Without `as_of` unchanged. | open |
| S3-18 | It shows the deployment as it stood at the end of that day: the criticality and windows it had then, what its latest scan up to that day reported, and that scan's `day` as `last_scan_day` (`null` when there was none). | S | Packages = the latest scan with `day` <= `as_of` (empty list `[]` when none, `last_scan_day: null`), ordered and shaped as a normal record. Criticality/windows = the latest change with `day` <= `as_of`, else the values at reset/import. Deployments exist at every day (they come from reset). Team callers see only their own deployments, as before. | open |
| S3-19 | History survives restart and kill (§2 durability): reads of the past after restart equal the reads before. | N | The journal replay rebuilds enough history for every day. A compact snapshot structure is fine; the bar of every answer < 0.5 s at the data limits applies to `as_of` reads too (180k open-exposure adversarial profile). | open |

## U. Upgrades

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| S3-20 | `POST /_test/import` also accepts a document exported by the stage-2 service: its releases require nothing, every package keeps its ecosystem, and the quarter continues from where the export left it. | N | The stage-2 export document (`stage-2/` at 80e3225, `GET /_test/export`) imports; releases get `requires: []`; stage-2 yanks, freezes and stored responses are preserved. Documents from stage 1 (S2 upgrade row) and from stage 3 continue to import. Import success 204, < 5 s at the limits. | open |
| S3-21 | A response completed before the export is repeated exactly as it was. | N | Stored responses of stage-2 export are replayed byte-equal as JSON on the same key+body, including their shape without `via` (an exposure inside an old stored response is not recomputed). New responses carry the stage-3 shape. | open |
| S3-22 | After such an import, `as_of` must also be at least the highest `day` the document records; earlier is 422 validation_failed. | N | Applies after a stage-2 (or stage-1) document is imported; the floor is that document's highest accepted day; `as_of` between the floor and the current highest day is answered from the imported state plus later changes (state at the floor day for days after, i.e. the imported fleet as it stood then). A stage-3 document exported and imported again keeps its full history (no floor, the same answers as before the export). | open |
| S3-23 | The imported quarter continues: the highest accepted day, tokens, idempotency keys and the days of plans carry over; stale_time uses the imported highest day. | N | As S2's import rows for stage-1 documents. | open |

## L. Limits and mandate rows

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| S3-24 | Stage-1 resource bars (§2) continue: every answer < 0.5 s at the data limits (300 deployments x 30 packages, 100 packages, 3,000 releases, 600 advisories x 10 ranges, 180k open exposures adversarial / 54k typical, now with up to 10 requirements per release), import/reset < 5 s, per-request limit 1 s, versions <= 64 chars. | N | Per R-LIMITS (stage-2 ledger): the 0.5 s bar is lead's ruling, the spec's hard limit is 1 s; loaded-host misses are disclosures, a persistent quiet-machine typical-profile miss is a BLOCK. `via` on 180k exposures and `as_of` reads and planner with requirements must meet it; the planner falls back to the reference past an operation bound (never a clock). | open |
| S3-25 | (Mandate) Judging container: 2 CPUs, 3 GiB, no outbound network; own Dockerfile, RUN.md and source inside `stage-3/`; MIT-compatible dependencies only (stdlib is fine). | N | `stage-3/` = copy of `stage-2/` at the accepted revision without Git metadata, extended; `stage-1/` and `stage-2/` are not changed (`git diff <accepted> HEAD -- stage-1 stage-2` empty). | open |
| S3-26 | (Mandate) Dashboard unchanged: S2-30..S2-38 continue (renders at 390x844 and 1280x800 stay valid; a design note is only extended if the page changes). | N | The dashboard reads `GET /summary` and `GET /exposures`; the extra `via` field changes nothing visible. | open |

## Rulings

- **R-DEFAULT3**: stage-3's default planner strategy is `reference` (S3-12). A candidate (e.g. a port of stage-2's `net_new` with requirements and the set step) comes only in an objective round, behind `PLANNER_STRATEGY`, default per lead's pick after measurement.
- **R-ORDER3**: R-ORDER/R-ORDER2 hold; new 422s (`requires`, `as_of`) sit in the body/query validation step; a release's own-package or duplicate requirement is 422, never 409.
- **R-HIST**: history is kept per day for exposures (with version and `via`), deployments (criticality, windows, last scan) and the weights inputs; an implementation may store diffs or snapshots, but reads must meet R-LIMITS and survive restart.
- **R-FOLDER3**: `stage-3/` = copy of `stage-2/` (80e3225056cf62ac5f108aafc8e2f08e6b8a7ace) without Git metadata, extended; `stage-1/` and `stage-2/` are not changed.
