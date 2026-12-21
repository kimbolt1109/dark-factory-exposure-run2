# Stage 2 requirements ledger

Source: `challenges/exposure/spec/stage-2.md` (changes to stage 1). Section references §n are
stage-1's. Cover: S = the supplied sample `stage_2/test_sample.py` touches it (smoke only);
N = no supplied check appears to cover it. Status stays open until the verifier's PASS names the
accepted revision. Stage 1's ledger (`ledger/stage-1.md`) rows 1-59 and 38a continue to hold
unless a row below changes them.

## Z. Carry-over

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| S2-0 | "The stage-1 requirements continue to apply, with the changes below." | S | The verifier re-runs every stage-1 probe against stage-2/, adapted only where a row below changes a stage-1 answer (versions per ecosystem, `ecosystem` field in records, the Idempotency-Key list, the export format). `stage-1/` is not touched. | PASS c8926d2 |

## E. Ecosystems

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| S2-1 | Every package belongs to an ecosystem `plain`, `wren`, `heron` or `crane`. A package is its ecosystem and its name together; `libz` in `wren` and `libz` in `crane` have their own releases and advisories; a deployment may run both. | S | Releases, advisories, scans, exposures, plans, yanks key on (ecosystem, package). | PASS c8926d2 |
| S2-2 | A release, an advisory and each entry of a scan's `packages` may carry `"ecosystem"`; without it the package is in `plain`. Any other value is 422. Wherever §1-§14 speak of a package they mean a package in its ecosystem. | S | The same optional `ecosystem` is accepted on `POST /yanks`. `null`, a non-string, `""` and any other string are 422. Unknown extra fields stay 422. | PASS c8926d2 |
| S2-3 | Every record that names a package carries its ecosystem beside it: release, advisory, deployment `packages` entries, exposures, plan upgrades (and yank answers). | S | The field is always present, `"plain"` for plain packages, including for stage-1-style requests. | PASS c8926d2 |
| S2-4 | A deployment's `packages` are in order of ecosystem name, then package name, each compared as a string (§3). | S | String order: crane < heron < plain < wren (corrected by lead 04:08; the first ledger text wrongly listed plain first). | PASS c8926d2 |
| S2-5 | `GET /exposures` takes one more optional query `ecosystem`: only exposures of packages in that ecosystem. Any other value = 422. | N | Combines with `deployment_id`, `limit`, `after`. Empty string = 422. Order of checks stays: `deployment_id` 404 before 422s. | PASS c8926d2 |
| S2-5a | Ordering of exposures stays `deployment_id` then `advisory_id` (§9); `after` is still `<deployment_id>/<advisory_id>`. | N | Two exposures of one deployment+advisory cannot exist for two ecosystems (an advisory has one package). | PASS c8926d2 |

## V. Versions

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| S2-6 | Each ecosystem has its own version text and order. Where a version is expected (release, range, scan), text that is not a version of the package's ecosystem, or is longer than 64 characters, = 422. A range's bounds are in its advisory's ecosystem. | S | Non-ASCII text = 422. A yank's `version` is also validated in its ecosystem. | PASS c8926d2 |
| S2-7 | "The same version": neither is older than the other, even when written differently. Every rule that compares versions uses this order; every rule about a released version means the same version, not the same text. | S | So releasing `2.0.0` after `2.0` (heron) = 409 already_released; a scan of `2.0.0` matches a release of `2.0`; a yank by either spelling names the release; "newer than the one it runs" and range tests use the order. | PASS c8926d2 |
| S2-8 | Records keep a version as the request that gave it wrote it: a release as released, ranges as published, a deployment's `packages` and an exposure's `version` as the latest scan wrote them, an upgrade as the plan wrote it. | S | A later scan that rewrites the same version differently updates the shown text of the deployment and of an exposure that stays open. A plan's upgrade names the release as it was released. A yank's answer names the release as released. | PASS c8926d2 |
| S2-9 | plain: as §3 (`MAJOR.MINOR.PATCH`, numbers of <= 9 digits, no leading zero). | S | | PASS c8926d2 |
| S2-10 | wren: `MAJOR.MINOR.PATCH`, optionally `-` pre-release, optionally `+` build metadata; each of pre-release and build = one or more dot-separated identifiers of `0-9A-Za-z-`; a pre-release identifier of only digits is numeric and must be a number (no leading zero, <= 9 digits); any other identifier is alphanumeric. | S | Build identifiers may be digits with leading zeros or any length (<= 64 total). Empty identifiers (`1.0.0-`, `1.0.0-a..b`, `1.0.0+`) = 422. | PASS c8926d2 |
| S2-11 | wren order: (1) MAJOR.MINOR.PATCH numerically; (2) a version without pre-release is newer than one with; (3) two pre-releases identifier by identifier from the left: numeric vs numeric as numbers, alphanumeric vs alphanumeric as strings, numeric newer than alphanumeric; a pre-release equal to the first identifiers of a longer one is older; (4) build metadata ignored. | S | `1.4.0+a` and `1.4.0+b` are the same version. | PASS c8926d2 |
| S2-12 | heron: optional epoch and `!`, a release, at most one suffix: `2.0`, `1!0.3`, `2.0rc1`, `2.0.post3`, `3.1.dev0`. Epoch is a number; the release is 1-5 numbers joined by dots; suffix is `a`/`b`/`rc` + number, or `.post`/`.dev` + number; nothing else may follow. | S | Numbers are <= 9 digits, no leading zero. A suffix number is required (`2.0rc` = 422). | PASS c8926d2 |
| S2-13 | heron order: (1) epoch; (2) release component by component, shorter taken as followed by zeros; (3) suffix: `.dev` < `a` < `b` < `rc` < none < `.post`; (4) same kind by number. | S | `2.0` and `2.0.0` are the same version. | PASS c8926d2 |
| S2-14 | crane: optional epoch and `:`, an upstream part, optionally `-` and a revision. Epoch is a number. Upstream starts with a digit; upstream and revision are each one or more of `0-9A-Za-z.+~`; a digit run in either is <= 9 digits and may have leading zeros. No revision means revision `0`. | S | Epoch with leading zeros = 422 (it is a "number"). Revision chars cannot include `-`, so `1.2-3-4` = 422. | PASS c8926d2 |
| S2-15 | crane order: epoch as number; then upstream parts; then revisions. A part is split from the left into alternating runs (non-digit run possibly empty, then digit run possibly empty, ...). Compare run by run at the first difference: digit runs as numbers (empty = 0); non-digit runs char by char with order `~` < end of run < letters < `.` < `+`; letters as strings. | S | End of a run sorts above `~` and below every letter. `1.0~rc1-1` < `1.0-1`. Leading zeros in a digit run do not matter (`1.01` same as `1.1`). | PASS c8926d2 |

## P. Plans

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| S2-16 | In a plan, upgrades of one wren/heron/crane package to the same version take one slot together, on any number of deployments. Each upgrade of a plain package takes its own slot. Rules 3 and 4 count slots: upgrades take at most `slots` slots, at most one upgrade per deployment and package; fewer than `slots` slots only when no further upgrade allowed by 3 would close an open exposure. | S | "Same version" by S2-7's order. Response `upgrades` is still a flat list of upgrades. | PASS 80e3225 (default planner net_new, reference is fallback); earlier PASS c8926d2 |
| S2-17 | A plan never upgrades to a yanked release (rule 3 allows only released, not yanked, versions). | S | Applies from the yank on, including to an exposure whose only closing version is yanked (no upgrade then). | PASS 80e3225 (default planner net_new, reference is fallback); earlier PASS c8926d2 |
| S2-18 | On a day a deployment is frozen (inside `from`..`until` of any freeze of it) a plan has no upgrade of it, whatever its windows. | N | A frozen deployment is also excluded from the rule-4 test. | PASS c8926d2 |
| S2-19 | Starting policy (§14) with packages in ecosystems, versions in their order, slots counted as above, no frozen deployment on the plan's day, no yanked release. The version an upgrade moves to is the oldest that closes the exposure and leaves the plan's upgrades taking at most `slots` slots; an exposure no such version closes is passed over and the walk continues to the end of the list. The upgrade names the release as it was released. | S | This is the REFERENCE strategy for stage 2 (default and fallback). Ranking, ties and "at most one upgrade per deployment+package" as in stage 1 (§14). | PASS 80e3225 (default planner net_new, reference is fallback); earlier PASS c8926d2 |

## Y. Yanked releases

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| S2-20 | `POST /yanks` (feed) `{ecosystem?, package, version, day}` -> 200 `{"yank": {ecosystem, package, version (as released), day}}`. | S | Status 200 (not 201). Body fields exactly those; extra = 422. | PASS c8926d2 |
| S2-21 | A version that has not been released = 409 unknown_release; a release already yanked = 409 already_yanked. Takes an Idempotency-Key as in §12. | N | Both state errors after stale_time; unknown_release first. Same-version spellings count as the same release. Replay rules as §12. A yank raises the highest accepted day with its 200. | PASS c8926d2 |
| S2-22 | From the yank on, no plan upgrades to the yanked release. A scan may still report a yanked release. | S | A yank changes no exposure and no deployment's `packages`. A yanked version cannot be released again (already_released). | PASS c8926d2 |

## F. Freezes

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| S2-23 | `POST /freezes` (team for own deployments, ops) `{deployment_id, from, until, day}` -> 201 `{"freeze": {deployment_id, from, until, day}}`. | S | Other callers (feed, scanner) = 403. Fields exactly those; integers (not booleans). | PASS c8926d2 |
| S2-24 | `from` is a day >= `day`; `until` is a day >= `from`. | N | Violations = 422. | PASS c8926d2 |
| S2-25 | An unknown deployment, or another team's to a team = 404 not_found. Takes an Idempotency-Key as in §12. | N | `deployment_id` is in the body: check order token (401) -> caller (403) -> body (422) -> repeated key -> stale_time -> 404. A well-formed id of no deployment = 404. Keys are scoped per caller (a team's keys are its own). | PASS c8926d2 |
| S2-26 | A deployment is frozen on every day from `from` to `until` of each of its freezes. | N | Inclusive bounds. Freezes accumulate. | PASS c8926d2 |
| S2-26a | Idempotency list of §12 gains `/yanks` and `/freezes`; export/import (§13) include yanks and freezes and the ecosystem fields. | N | Missing or invalid key = 422. | PASS c8926d2 |

## U. Upgrades (state transfer from stage 1)

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| S2-27 | `POST /_test/import` also accepts a document exported by the stage-1 service. Every package in it is in `plain`; the quarter continues from where the export left it. | N | "The stage-1 service" = the accepted `stage-1/` folder (final revision 4661317), whose export format the builder must read: marker, key set, digest. Imported records get `ecosystem: plain`. Highest day, tokens held, releases, advisories, scans, changes, exposures (opened_day, fix_by), plans, completed responses all carry over. | PASS c8926d2 |
| S2-28 | A response completed before the export is repeated exactly as it was. | N | The stored stage-1 response bodies are replayed byte-for-byte equivalent JSON (no `ecosystem` fields added to them). The same key with a different body or path = 409 idempotency_key_reuse as before. New requests after import answer in the stage-2 shape. | PASS c8926d2 |
| S2-29 | A document that neither service produced = 422 and changes nothing (§13). The stage-2 export round-trips. | N | A damaged stage-1 document (bad digest) = 422. | PASS c8926d2 |

## D. Dashboard

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| S2-30 | `GET /dashboard` serves a page for operations, needs no token, is served by the service itself and loads nothing from any other host. SSR and CSR both permitted. | S | `Content-Type: text/html`; no external URLs for scripts, styles, fonts, images; CSP-free is fine. `/dashboard` is exempt from the bearer rule. | PASS c8926d2 |
| S2-31 | `dashboard-token`: text input for the ops token. `dashboard-open`: button that reads the fleet with that token and shows it. `dashboard-refresh`: reads the fleet again keeping the token and the ecosystem filter. | S | The page reads with `GET /summary` and `GET /exposures` (limit 50, `ecosystem` when chosen) using the token. Refresh while not opened is a no-op. | PASS c8926d2 |
| S2-32 | `dashboard-error`: visible, with a message, when the token is not the ops token, and no part of the fleet is shown with it; absent or hidden otherwise. | N | Wrong/empty/team token = error shown. A failed attempt after a success hides the earlier fleet. Success after failure hides the error. | PASS c8926d2 |
| S2-33 | `summary-day`, `summary-open-exposures`, `summary-overdue`, `summary-exploited-open`, `summary-risk`: the five fields of `GET /summary` each as a plain decimal integer. | S | No thousands separators, no units. | PASS c8926d2 |
| S2-34 | `exposures-ecosystem`: a `select` with five options, values empty string (every ecosystem) and the four ecosystems. Choosing one shows the matching exposures. | N | Option order: "", plain, wren, heron, crane. Choosing re-reads (when the dashboard is open) and keeps the filter on refresh. | PASS c8926d2 |
| S2-35 | `exposures`: container whose children are the exposure rows: the first 50 exposures of `GET /exposures` in the chosen ecosystem, in that order. | N | Exactly the rows (no header row inside the container) so child count = rows shown. | PASS c8926d2 |
| S2-36 | Per row: `exposure-{deployment_id}/{advisory_id}` (row), `...-package` (`heron libz`: ecosystem then package), `...-version` (the exposure's `version`), `...-due` (fix_by as plain decimal integer), `...-state` (`exploited`, else `overdue`, else `open`). | S | Text escaped for HTML; the test ids literally contain `/`. The version text is as the latest scan wrote it. | PASS c8926d2 |
| S2-37 | Before `dashboard-open` succeeds, no `summary-*` or `exposure-*` element is visible. | N | Not rendered at all, or `hidden`/`display:none`. | PASS c8926d2 |
| S2-38 | (Mandate) screen note and renders: builder writes a design note in the stage folder (layout, each state, phone and desktop widths), renders every state at both widths, fixes at most once; verifier screenshots every state at phone and desktop widths and reads them against the note. | N | States: initial (before open), error, loaded with exposures, loaded with none, ecosystem filter chosen, after refresh. Widths: phone 390x844, desktop 1280x800. No horizontal scroll at phone width. | PASS c8926d2 |

## Cross-cutting rulings (stage 2)

- **R-ECO**: internally a package key is (ecosystem, package); order of records in any list that sorts by package sorts by ecosystem then package (strings).
- **R-DEFAULT**: stage-2's default planner strategy is `reference` (the stage-2 starting policy above). Stage-1's `net_new` module may be ported (slots, ecosystems, yanks, freezes) only behind the switch, default off, until lead says otherwise in the objective round.
- **R-ORDER2**: stage-1's R-ORDER holds; for `POST /freezes` the unknown/foreign deployment is a state step (404 after stale_time), as for `POST /tokens`' unknown team; yank state order: unknown_release, then already_yanked.
- **R-LIMITS**: stage-1 resource bars still apply (every answer < 0.5 s at the data limits, import/reset < 5 s); the dashboard page loads in < 0.5 s; versions <= 64 chars.
- **R-FOLDER**: `stage-2/` = copy of `stage-1/` (4661317) without Git metadata, extended; `stage-1/` is not changed. Dockerfile, RUN.md, source inside `stage-2/`.
