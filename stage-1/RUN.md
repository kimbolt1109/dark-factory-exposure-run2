# Exposure service, stage 1

Python 3.12, standard library only (no third-party packages, nothing is installed at build or run time).

## Build and start

```sh
docker build -t exposure-stage1 stage-1
docker run --rm -p 8080:8080 -e PORT=8080 exposure-stage1
```

The service listens on `$PORT` (default 8080). `GET /health` answers `200` once the saved state has been loaded.

## Durability

State is kept in `/var/lib/exposure/journal.log` inside the container (override with `DATA_DIR`).
Every state change is written and flushed to disk before its response is sent, so state survives
`docker restart`, `docker kill` followed by `docker start`, and a container stopped without any chance
to shut down. To also keep it across `docker rm`, mount a volume: `-v exposure-data:/var/lib/exposure`.

## Layout

| Module | Role |
|---|---|
| `app/api.py` | routing, caller checks, check order, endpoints, retries (idempotency keys) |
| `app/validation.py`, `app/versions.py` | field, body and version rules |
| `app/state.py`, `app/model.py` | state, exposure index, deterministic transitions |
| `app/journal.py` | checksummed append-only journal, group commit, torn-tail recovery |
| `app/transfer.py` | `/_test/export` and `/_test/import` documents |
| `app/planner/` | planner strategies behind one interface; `reference.py` is the section 14 policy (fallback), `net_new.py` is the default |
| `app/server.py`, `app/__main__.py` | HTTP/1.1 server and start-up |

## Planner configuration

`app/config.py` holds `DEFAULT_STRATEGY = "net_new"` (the reference stays registered and is the fallback). The environment variable `PLANNER_STRATEGY`
selects another registered strategy; an unknown name uses the reference. Plans never depend on the clock.

## Local checks

```sh
python -m unittest discover -s stage-1/tests -t stage-1
```
