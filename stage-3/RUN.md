# Exposure service, stage 3

Python 3.12, standard library only (no third-party packages, nothing is installed at build or run time).

## Build and start

```sh
docker build -t exposure-stage3 stage-3
docker run --rm -p 8080:8080 -e PORT=8080 exposure-stage3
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
| `app/journal.py` | checksummed append-only journal, group commit, torn-tail recovery |
| `app/transfer.py`, `app/import_stage1.py` | `/_test/export` and `/_test/import` documents (stage 3 keeps the history behind `as_of`); readers of the stage-2 and stage-1 documents (the `as_of` floor is the highest day the old document records) |
| `app/dashboard.py` | the dashboard page (inline HTML, CSS and JavaScript, no external host) |
| `app/planner/` | planner strategies behind one interface; `net.py` is the default (best net gain first); `reference.py` is the stage-3 starting policy (stage-2 policy with rule 3 on requirements, and the set step for exposures no single upgrade closes) and the fallback; its work is bounded by a count of operations, past which the plan so far is the answer |
| `app/server.py`, `app/__main__.py` | HTTP/1.1 server and start-up |

## Planner configuration

`app/config.py` holds `DEFAULT_STRATEGY = "setrank"`. The environment variable `PLANNER_STRATEGY`
selects another registered strategy; `PLANNER_STRATEGY=reference` gives the stage-3 starting policy, which is also the fallback of `net` and `setrank` (`PLANNER_STRATEGY=net` gives the round-1 strategy)
(an unknown name uses the reference). `net` (module `app/planner/net.py`) takes the single upgrade with the best net gain that rule 3 and the slots allow,
again and again, then lets the reference go on from that plan (its walks and set step), so rules 1-4 hold as for the reference; past an
operation count, or with more than 40,000 open exposures, the whole plan is the reference's. `setrank` (module `app/planner/setrank.py`) is `net` with
one more phase: when requirements keep single upgrades out, it adds, best net gain per slot first, the sets of upgrades of a deployment (a library and its
clients) that rule 3 allows, within its own operation count (past it the reference goes on from the plan so far). Plans never depend on the clock.

## Local checks

```sh
python -m unittest discover -s stage-3/tests -t stage-3
```

## Stage 3 in short

- Releases may carry `requires`; every exposure carries `via`; `GET /exposures`, `GET /summary` and `GET /deployments/{id}` take `as_of` (answered from history kept in the journal, so it survives restarts).
- `/_test/import` reads stage-3, stage-2 and stage-1 documents. A stage-2 or stage-1 document has no history before its own highest day, so `as_of` below that day is 422 until the quarter moves on.
