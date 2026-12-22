# Exposure service, stage 4

Python 3.12, standard library only (no third-party packages, nothing is installed at build or run time).

## Build and start

```sh
docker build -t exposure-stage4 stage-4
docker run --rm -p 8080:8080 -e PORT=8080 exposure-stage4
```

The service listens on `$PORT` (default 8080). `GET /health` answers `200` once the saved state has been loaded.
The operations dashboard is `GET /dashboard` (no token in the request; the page asks for the operations token and reads `/summary` and `/exposures`). Its design note is `DASHBOARD.md`.

## Durability

State is kept in `/var/lib/exposure/journal.log` inside the container (override with `DATA_DIR`).
Every state change is written and flushed to disk before its response is sent, so state survives
`docker restart`, `docker kill` followed by `docker start`, and a container stopped without any chance
to shut down. To also keep it across `docker rm`, mount a volume: `-v exposure-data:/var/lib/exposure`.

## Layout

| Module | Role |
|---|---|
| `app/api.py` | routing, caller checks, check order, endpoints, retries (idempotency keys) |
| `app/validation.py` | field and body rules |
| `app/eco/` | one module per ecosystem (`plain`, `wren`, `heron`, `crane`): version syntax and order key |
| `app/state.py`, `app/model.py` | state, exposure index, deterministic transitions |
| `app/history.py` | the read side of the state: what was open on a day as known now or as known on a later day (`as_of`, `known`), the views, the exposure listing and the summary |
| `app/journal.py` | checksummed append-only journal, group commit, torn-tail recovery |
| `app/transfer.py`, `app/import_stage1.py` | `/_test/export` and `/_test/import` documents: the stage-4 document is the request log (`base` + `log`, replayed on import, so what was known on each day can still be read); readers of the stage-3, stage-2 and stage-1 documents (the `as_of`, scan and `known` floors are the highest day the old document records) |
| `app/dashboard.py` | the dashboard page (inline HTML, CSS and JavaScript, no external host) |
| `app/planner/` | planner strategies behind one interface; `reference.py` is the stage-3 starting policy with the stage-4 rule that exposures accepted on the plan's day are left off (stage-2 policy with rule 3 on requirements, and the set step for exposures no single upgrade closes), and the fallback of every strategy (`PLANNER_STRATEGY=reference` selects it); `net.py` (best net gain first, the default) also leaves accepted exposures off; its work is bounded by a count of operations, past which the plan so far is the answer |
| `app/server.py`, `app/__main__.py` | HTTP/1.1 server and start-up |

## Planner configuration

`app/config.py` holds `DEFAULT_STRATEGY = "net"`. The environment variable `PLANNER_STRATEGY`
selects another registered strategy; `PLANNER_STRATEGY=reference` gives the reference (the stage-3 starting policy, accepted exposures left off), which is also the fallback of `net`
(an unknown name uses the reference). `net` (module `app/planner/net.py`) takes the single upgrade with the best net gain that rule 3 and the slots allow,
again and again, then lets the reference go on from that plan (its walks and set step), so rules 1-4 hold as for the reference; past an
operation count, or with more than 40,000 open exposures, the whole plan is the reference's. Plans never depend on the clock.

## Local checks

```sh
python -m unittest discover -s stage-4/tests -t stage-4
```

## Stage 4 in short

- The feed amends (`POST /advisories/{id}/amendments`) and withdraws (`.../withdrawal`) advisories; a flag may carry `since`. Advisory records carry `amended_day` and `withdrawn_day`.
- Requests have a moment (day, acceptance order). A scan may be dated up to 14 days before the highest day (a late scan): the deployment's exposures are derived again from its scans and the advisories' revisions (`State.derive`), so `opened_day` can lie in the past. `fix_by` follows the severity on the day read.
- `known` (with `as_of`) on `GET /exposures` and `GET /summary` reads day `as_of` as it was known at the end of day `known`: the log prefix before the first accepted request with a day above `known` (`State.cutoff`; only deployments with a late scan accepted after the cutoff are derived again).
- `POST /acceptances` accepts the risk of an exposure until a day: `accepted_until` on exposure records, no `overdue`, weight 0, and the planner leaves such an exposure off.
- The state is a function of the ordered records (`State.apply`): the journal replays them after a restart, and the stage-4 export is `base` (the reset body, or the older document it was imported from) plus the log.

## Stage 3 in short

- Releases may carry `requires`; every exposure carries `via`; `GET /exposures`, `GET /summary` and `GET /deployments/{id}` take `as_of` (answered from history kept in the journal, so it survives restarts).
- `/_test/import` reads stage-3, stage-2 and stage-1 documents. A stage-2 or stage-1 document has no history before its own highest day, so `as_of` below that day is 422 until the quarter moves on.
