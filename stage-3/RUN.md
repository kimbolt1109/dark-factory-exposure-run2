# Exposure service, stage 2

Python 3.12, standard library only (no third-party packages, nothing is installed at build or run time).

## Build and start

```sh
docker build -t exposure-stage2 stage-2
docker run --rm -p 8080:8080 -e PORT=8080 exposure-stage2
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
| `app/transfer.py`, `app/import_stage1.py` | `/_test/export` and `/_test/import` documents; the reader of the stage-1 document |
| `app/dashboard.py` | the dashboard page (inline HTML, CSS and JavaScript, no external host) |
| `app/planner/` | planner strategies behind one interface; `reference.py` is the stage-2 starting policy (slot sharing, yanks, freezes) and the fallback; `net_new.py` is the default (best net gain per deployment and package, slots counted as plans count them, answers with the reference past an operation budget) |
| `app/server.py`, `app/__main__.py` | HTTP/1.1 server and start-up |

## Planner configuration

`app/config.py` holds `DEFAULT_STRATEGY = "net_new"`. The environment variable `PLANNER_STRATEGY`
selects another registered strategy (`PLANNER_STRATEGY=reference` gives the starting policy); an unknown name uses the reference. Plans never depend on the clock.

## Local checks

```sh
python -m unittest discover -s stage-2/tests -t stage-2
```
