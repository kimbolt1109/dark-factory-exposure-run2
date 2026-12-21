# Stage 1 requirements ledger

Source: `challenges/exposure/spec/stage-1.md`. Cover column: S = the supplied sample test
(`stage_1/test_sample.py`) touches it (a smoke path only, not the graded suite); N = no supplied check
appears to cover it. Status: open until the verifier's PASS row for the accepted revision.

Rulings (R) are lead decisions for ambiguity; builder and verifier both work from them.

## A. Invariants and scope (§1)

| # | Requirement (spec sentence) | Cover | Ruling | Status |
|---|---|---|---|---|
| 1 | §1.1 What a deployment runs is what its latest scan reported. Nothing else changes it. | S | Plans, changes, advisories, releases never alter `packages`. "Latest" = the most recently accepted scan. | PASS 0a2f35b |
| 2 | §1.2 A deployment is exposed to an advisory exactly while it runs the advisory's package at a version inside one of the advisory's ranges. | S | Evaluated on scan and on advisory publication. | PASS 0a2f35b |
| 3 | §1.3 A plan upgrades only deployments whose windows include the plan's day, only packages the deployment runs, only to a released version newer than the one it runs; at most `slots` upgrades and at most one per deployment and package. | S | "windows" are the deployment's values at plan time (changes already applied). Released = a release exists (any release day). | PASS 0a2f35b |
| 4 | §1.4 A plan makes fewer than `slots` upgrades only when no further upgrade allowed by 3 would close an open exposure. | N | Follow §14 policy (R-PLAN). Never stop early. | PASS 0a2f35b |
| 5 | §1.5 An exposure's fix-by day is set when the exposure opens and never changes. | N | Not moved by changes, re-scans that keep it open, or exploit flags. | PASS 0a2f35b |
| 6 | §1 Days are integers, all arithmetic exact. | N | Integer arithmetic only, no floats. A JSON boolean or a float such as 3.0 is not an integer (422). | PASS 0a2f35b |
| 7 | §1 Teams and deployments all exist before they can be referenced. | N | No create endpoints. | PASS 0a2f35b |
| 8 | §1 Rules hold for concurrent requests and retries. | N | Requests are linearizable (one global order). Each response is built from the state after the previous one in that order. | PASS 0a2f35b |

## B. Delivery and resources (§2)

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| 9 | §2 HTTP service, `Dockerfile` and `RUN.md` with a command that builds and starts it without manual setup. Layout `stage-1/` holds Dockerfile, RUN.md, source. | N | Image built from `stage-1/`, started with `-e PORT=<port>` and a port mapping. No credentials in any file. | PASS 0a2f35b |
| 10 | §2 Start to first healthy response 60 s; `GET /health` 200 once ready. | S | Listen only when state is loaded. | PASS 0a2f35b |
| 11 | §2 2 vCPU, 3 GiB, up to 50 requests in flight, no outbound network at run time (available at build). | N | Dependencies installed at build. MIT-compatible licences only. | PASS 0a2f35b |
| 12 | §2 Data volume: 20 teams, 300 deployments, 100 packages, 3,000 releases, 600 advisories, 30 packages per deployment, 180 days. Per-request timeout 1 s (10 s for `/_test/reset`, `/_test/import`). | N | Bar (mandate): every answer at the maximum volume under 0.5 s; reset/import under 5 s. Plans and exposure lists use incremental indexes, not a rescan of all pairs per request. | PASS 0a2f35b |
| 13 | §2 State survives a restart, including a kill with no shutdown: every response sent stays true after it. | N | Durable commit (fsync) before the response is written. Data directory is inside the image's filesystem path that persists across `docker restart`/kill+start (a declared volume is not assumed). | PASS 0a2f35b |

## C. Days and versions (§3)

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| 14 | §3 Every state-changing request carries `day`, integer >= 0. The service never uses its own clock. | S | Missing/wrong type/negative day = 422. | PASS 0a2f35b |
| 15 | §3 A request whose `day` is lower than the highest accepted `day` is refused `409 stale_time`, changing nothing. Equal day is accepted. | N | Order position: after the repeated-key check, before state checks (R-ORDER). | PASS 0a2f35b |
| 16 | §3 The highest accepted day rises only with a 200 or 201. Refusals never raise it. | N | Reset sets it to 0. Import restores it. | PASS 0a2f35b |
| 17 | §3 Day `d` is in a deployment's windows when `d mod 7` is one of its `windows`. | S | | PASS 0a2f35b |
| 18 | §3 Version is MAJOR.MINOR.PATCH: three non-negative integers of at most 9 digits, no leading zero (`0` allowed), nothing else. Compared numerically per component. Any other text where a version is expected is 422. | N | Regex `^(0\|[1-9][0-9]{0,8})\.(0\|[1-9][0-9]{0,8})\.(0\|[1-9][0-9]{0,8})$`; non-string (number, null) is 422 where a version is required. Whitespace, `+`, `-`, `v` prefix = 422. | PASS 0a2f35b |
| 19 | §3 Range `{introduced: version or null, fixed: version or null}`; v is inside when introduced is null or v >= introduced, and fixed is null or v < fixed. When both are versions, introduced is older than fixed. | N | Both keys required (may be null). `introduced == fixed` or introduced newer = 422. Both null = every version. Extra key = 422. | PASS 0a2f35b |
| 20 | §3 Package name `^[a-z0-9][a-z0-9-]{0,63}$`; ids `^[A-Za-z0-9_.:-]{1,64}$`; orders by string comparison character by character. | N | Python-style code point comparison of the raw strings. Use `\Z`-style anchoring: a trailing newline does not match. | PASS 0a2f35b |

## D. Runtime contract (§4)

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| 21 | §4 Errors are `{"error": {"code", "message"}}` with the documented status. Malformed body, missing field, wrong type, out-of-range value = `422 validation_failed`. | N | Non-JSON, non-object body, empty body where one is needed = 422. | PASS 0a2f35b |
| 22 | §4 A body, or object inside it, with a field not named for it = 422. | N | Applies to every request object, nested objects (ranges, package entries) and the reset body. | PASS 0a2f35b |
| 23 | §4 Unknown id in a path = 404 not_found. | S | A path id not matching the id regex is also unknown, so 404. Unknown route 404 not_found. | PASS 0a2f35b |
| 24 | §4 Check order, first failure wins: token, caller permission, path ids, body, repeated key, stale_time, state. | N | See R-ORDER. | PASS 0a2f35b |
| 25 | §4 `POST /_test/reset` replaces all state with the body and returns 204; invalid body = 422 and changes nothing. | S | Body: `teams`, `deployments`, `feed_token`, `scanner_token`, `ops_token`, all required, no extras. No auth. Ids/tokens unique non-empty strings (team ids unique, deployment ids unique, all tokens distinct across teams, feed, scanner, ops); ids match the id regex; criticality int 1..5; windows non-empty list of distinct ints 0..6 in given order; each team_id listed. Empty teams/deployments lists allowed. After reset: highest day 0; no releases, advisories, scans, plans, keys, token history except the reset tokens. | PASS 0a2f35b |

## E. Callers (§5)

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| 26 | §5 Every endpoint except `/health` and `/_test/*` requires `Authorization: Bearer <token>`. Missing or unknown token = 401 unauthenticated. | N | Wrong scheme, empty token, malformed header = 401. | PASS 0a2f35b |
| 27 | §5 Known token not allowed to make the call = 403 forbidden. | N | feed: POST /releases, POST /advisories, POST /advisories/{id}/exploited. scanner: POST scans. team: GET own deployment and GET /exposures. ops: POST /plans, POST changes, POST /tokens, GET /deployments/{id}, GET /exposures, GET /advisories/{id}, GET /summary. Everything else is 403 (e.g. team on GET /summary or GET /advisories/{id}; feed on GET /exposures). | PASS 0a2f35b |
| 28 | §5 Another team's deployment is 404 to a team, not 403. | S | Applies to GET /deployments/{id} and to `deployment_id` in GET /exposures. | PASS 0a2f35b |
| 29 | §5 `POST /tokens` (ops): body names exactly one of `role`, `feed` or `scanner`, and `team_id`; anything else 422. Unknown team 404. A token any caller holds or has held = 409 token_taken. The old token becomes unknown; the new acts as that caller; the answer does not repeat the token. | S | Supplied sample sends `{"role":"feed","token":"feed-2","day":0}` (no team_id) and expects 200, so: accepted bodies are exactly `{token, day, team_id}` (team token) or `{token, day, role}` with role in `feed`,`scanner` (no team_id; team_id present with role = 422) or `{token, day, role:"team", team_id}`. `token` is a string, 1..256 chars of printable ASCII without whitespace. Answer 200 `{"token": {"team_id": "t1", "day": 12}}` for a team and `{"token": {"role": "feed", "day": 0}}` for feed/scanner. Order of state checks: unknown team 404, then token_taken 409. Every token ever given (reset tokens included) stays "held" forever, including the caller's own current token. Ops token cannot be replaced. | PASS 0a2f35b |

## F. Releases (§6)

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| 30 | §6 `POST /releases` (feed) `{package, version, day}` -> 201 `{"release": {package, version, day}}`. | S | | PASS 0a2f35b |
| 31 | §6 A package exists once it has a release. Releasing an already released package+version = 409 already_released. | N | Duplicate checked after stale_time. | PASS 0a2f35b |

## G. Advisories (§7)

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| 32 | §7 `POST /advisories` (feed): `advisory_id, package, ranges (1..10), severity int 0..100, likelihood int 0..1000, day`. 201 `{"advisory": {advisory_id, package, ranges, severity, likelihood, published_day, exploited_day: null}}`. The package need not have a release. | S | Ranges echoed as given. | PASS 0a2f35b |
| 33 | §7 Known `advisory_id` = 409 already_exists. | N | After stale_time. | PASS 0a2f35b |
| 34 | §7 `POST /advisories/{id}/exploited` (feed) `{day}` -> 200 `{"advisory": {..., "exploited_day": 9}}`. Already flagged = 409 already_exploited. | S | Unknown advisory 404 (path). | PASS 0a2f35b |
| 35 | §7 `GET /advisories/{advisory_id}` (ops) -> `{"advisory": {...}}`. | S | | PASS 0a2f35b |

## H. Deployments and scans (§8)

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| 36 | §8 `POST /deployments/{id}/scans` (scanner) `{day, packages:[{package, version}]}` -> 200 `{"deployment": {...}}`; the list replaces everything the deployment runs; empty list = runs nothing. | S | Each entry has exactly `package`, `version`. | PASS 0a2f35b |
| 37 | §8 A package listed twice = 422; a package+version not released = 409 unknown_release. | N | 422 (body) before 409 (state). | PASS 0a2f35b |
| 38 | §8 `GET /deployments/{id}` (team own, ops) -> `{"deployment": {deployment_id, team_id, criticality, windows, packages, last_scan_day}}`; `packages` in package order; `last_scan_day` null before the first scan. | S | Package order = package name string order. `windows` as last set (given order). `last_scan_day` = day of the latest accepted scan. | PASS 0a2f35b |
| 38a | §8 `POST /deployments/{id}/changes` (ops) `{day, criticality?, windows?}`, at least one of the two, each as in §4 -> 200 `{"deployment": {...}}`. | S | A body with neither = 422. | PASS 0a2f35b |
| 39 | §8 From the change's `day` on, the deployment has the new values: record, weights (§11), later plans use them. A change does not move the fix-by of an exposure already open. | N | Because days never go backwards, the latest change is always the value on the highest accepted day. | PASS 0a2f35b |

## I. Exposures (§9)

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| 40 | §9 An exposure is a deployment exposed to an advisory. It opens on the day rule 2 starts to hold, through a scan (the scan's `day`) or through the advisory's publication (its `day`), and closes on the day it stops holding. Closed then holding again = a new exposure. | S | If a scan keeps a pair inside the ranges (even on a different in-range version) the exposure stays open, same `opened_day`/`fix_by`, `version` shows the version now run. An advisory published for a package nobody runs opens nothing. | PASS 0a2f35b |
| 41 | §9 Fields `deployment_id, advisory_id, package, version, opened_day, fix_by, exploited, overdue`. | S | | PASS 0a2f35b |
| 42 | §9 `fix_by = opened_day + 7` severity >= 90, `+30` for 70..89, `+90` for 40..69, `+180` below 40. | S | | PASS 0a2f35b |
| 43 | §9 `exploited` true once the advisory has an `exploited_day`; `overdue` true when the highest accepted day > `fix_by`. | S | Computed at read time against the current highest day. | PASS 0a2f35b |
| 44 | §9 `GET /exposures` -> `{"exposures": [...], "has_more": bool}` open exposures ordered by `deployment_id` then `advisory_id` (string order). Team sees own deployments only; ops all. | S | | PASS 0a2f35b |
| 45 | §9 Query `deployment_id` (that deployment's only), `limit` (1..500, default 100), `after` (`<deployment_id>/<advisory_id>`: continue with those after it). Unknown deployment, or another team's to a team, = 404. Bad `limit` or malformed `after` = 422. | N | `limit` must be a base-10 integer string (no sign, no fraction, no whitespace). `after` splits on the single `/` into two non-empty strings matching the id regex, else 422; it need not name an existing exposure. Check `deployment_id` (404) before `limit`/`after` (422). Unknown query parameters are ignored. `has_more` true iff more exposures follow the page. | PASS 0a2f35b |

## J. Plans (§10) and the starting policy (§14)

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| 46 | §10 `POST /plans` (ops) `{day, slots int 0..1000}` -> 201 `{"plan": {day, slots, upgrades: [{deployment_id, package, version}]}}`. Rules 3 and 4 of §1. | S | `slots` 0 gives an empty list. | PASS 0a2f35b |
| 47 | §10 One plan per day; a day that already has one = 409 already_planned. | N | After stale_time. | PASS 0a2f35b |
| 48 | §10 An upgrade closes an exposure when the advisory's ranges do not contain the upgrade's version. A plan changes nothing a deployment runs. | S | The plan call itself raises the highest accepted day to the plan's `day` (201). | PASS 0a2f35b |
| 49 | §14 R-PLAN reference (the default strategy, to be kept as the fallback): list each open exposure on a deployment whose windows include the plan's day and which some released version newer than the one run would close; rank by weight on the plan's day (highest first), tie: lower `deployment_id`, then lower `advisory_id`; in order, if the plan has no upgrade for that deployment+package yet, add one to the OLDEST released version newer than the one run that lies outside every range of that advisory; stop at `slots` upgrades or the end of the list. | S | Weight uses criticality, exploited and overdue on the plan's day (§11). Upgrades are listed in the order added. | PASS 4661317 (default planner is net_new; reference is the fallback) |

## K. Risk and loss (§11)

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| 50 | §11 weight = criticality x severity x (10 if exploited_day <= d else 1) x (5 if d > fix_by else 1), criticality as on day d. | S | Exact integers. | PASS 0a2f35b |
| 51 | §11 `GET /summary` (ops) -> `{day, open_exposures, overdue, exploited_open, risk}` as of the highest accepted day; `risk` = sum of weights of open exposures on that day. | S | `day` = highest accepted day (0 after reset). | PASS 0a2f35b |
| 52 | §11 A quarter's loss is the sum over its days of weights of exposures holding after that day's plan is carried out. (Objective: lower loss than the starting policy; scored by the supplied function.) | S | Objective only; the default strategy is the reference until lead says otherwise. | PASS 4661317 (default planner is net_new; reference is the fallback) |

## L. Retries (§12)

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| 53 | §12 `POST /releases`, `/advisories`, `/advisories/{id}/exploited`, `/deployments/{id}/scans`, `/deployments/{id}/changes`, `/tokens`, `/plans` require `Idempotency-Key` of 1..200 characters; missing or invalid = 422. | N | Not required for `/_test/*` or GET. Invalid = empty or more than 200 characters or containing control characters. Header validation sits with the body step (422). | PASS 0a2f35b |
| 54 | §12 Keys are scoped to the caller, not to its token; a caller keeps its keys when it gets a new token. | N | Caller = feed / scanner / ops (/ a team). Same key from two callers is independent. | PASS 0a2f35b |
| 55 | §12 Same key + same body returns the first response again (status and body), changing nothing — including a first response that was a refusal. | S (replay by world) | Same body = equal as parsed JSON (key order and whitespace ignored). Responses recorded: every response produced from the repeated-key step onward (success, stale_time, already_*, unknown_release, token_taken, unknown team). Earlier refusals (401/403/404 path/422) are not recorded and the key stays free. | PASS 0a2f35b |
| 56 | §12 Same key with a different body or on a different path = 409 idempotency_key_reuse. | N | Path compared with ids substituted (the concrete path). | PASS 0a2f35b |
| 57 | §12 A repeat is recognised before the stale_time check. Also after restart (§2). | N | The key record is committed with the original change in the same durable write. | PASS 0a2f35b |

## M. State transfer (§13)

| # | Requirement | Cover | Ruling | Status |
|---|---|---|---|---|
| 58 | §13 `GET /_test/export` returns a JSON document from which `POST /_test/import` restores the service: reset teams/deployments/tokens, every release, advisory, scan, change, new token, exposure and plan, the highest day, and the completed responses of §12. Import success 204; after import the service behaves as the exporting one. | N | Document is the service's own, includes a format marker and an integrity digest. Import replaces all state in one durable write. No auth. | PASS 0a2f35b |
| 59 | §13 Import of a document the service did not produce = 422 validation_failed and changes nothing. | N | Any structural mismatch, wrong marker, bad digest, wrong types = 422. Includes a valid reset body, and `{}`. | PASS 0a2f35b |

## Cross-cutting rulings

- **R-ORDER** (§4 order): 1 token known? (401) -> 2 may this caller call this endpoint? (403) -> 3 path ids exist and, for a team, are its own (404) -> 4 body valid incl. Idempotency-Key header (422) -> 5 repeated key: same key+same body+same path returns the stored response; same key otherwise 409 idempotency_key_reuse -> 6 stale_time -> 7 state (unknown team in `POST /tokens` 404, then token_taken; already_released, already_exists, already_exploited, unknown_release, already_planned). A response that passes step 5 and is stored is produced inside the same durable write that changed the state.
- **R-PLAN** the starting policy of §14 is the default strategy and the fallback of every other strategy. A slower strategy must be bounded by an operation count sized for the data limits (answer under 0.5 s) and fall back to the reference past it; no decision by the clock; same inputs give same outputs.
- **R-HTTP**: JSON bodies `Content-Type: application/json`; HEAD/unsupported methods may answer 404/405 with the error envelope.
- **R-DURABLE**: every accepted change is on disk (fsync) before its response is written; store everything needed to rebuild state and the response records.
