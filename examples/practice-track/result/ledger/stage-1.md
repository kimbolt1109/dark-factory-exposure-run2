# Stage 1 requirements ledger

Source: `challenges/toy/spec/stage-1.md` (rows L1 to L23) and the job message (rows J1 to J3).
"Checks" says whether the supplied checks (the isolated harness run and `test/stage_1`) appear to cover the row.
Status: open, passed or blocked.

| Row | Source sentence | Checks | Status |
|---|---|---|---|
| L1 | "Create the service source, a `Dockerfile`, and a short `RUN.md` in one directory." | yes (build, repository check) | passed |
| L2 | "The command in `RUN.md` must build and start the service with no manual steps." (ruling A1) | no | passed |
| L3 | "Stage 1 needs only an API. Any language or framework is fine; memory-only storage is fine." | permission, nothing to test | passed |
| L4 | "The counter starts at **0** when the service starts." | no (every test resets first) | passed |
| L5 | "Bind `0.0.0.0` and read the listening port from `PORT`, defaulting to `8080`." (ruling A2) | partly (only PORT 8080) | passed |
| L6 | "Your `Dockerfile` is built and the container started, with up to 60 seconds to become healthy." | yes | passed |
| L7 | "Limits: 2 CPUs, 3 GiB memory, 5 seconds per request (10 for reset)." | partly | passed |
| L8 | "Install dependencies during the Docker build; no internet is available at run time." | yes (isolated mode) | passed |
| L9 | "All endpoints are public." | yes | passed |
| L10 | "JSON responses use `Content-Type: application/json`; adding `charset=utf-8` is fine." | partly (not on health) | passed |
| L11 | `GET /health` returns `200 {"status":"ok"}`, effect "None". | yes | passed |
| L12 | `GET /counter` returns `200 {"value":0}`: "Returns the current value; does not change it". | yes | passed |
| L13 | `POST /counter/increment` returns `200 {"value":1}`: "Adds exactly 1 and returns the new value". (rulings A3, A4) | partly (no large values) | passed |
| L14 | `POST /_test/reset` with `{"value":7}` returns `204`, empty body: "Replaces the value with 7". | yes | passed |
| L15 | "All clients share the same counter." (ruling A5) | partly (sequential only) | passed |
| L16 | "Two successive increments from 7 return 8, then 9; the next read returns 9." | yes | passed |
| L17 | "Increment accepts an empty request body or `{}`." (ruling A6) | partly | passed |
| L18 | "Every request is a new increment." (ruling A5) | partly (no concurrency) | passed |
| L19 | "Reset is synchronous: once it returns, the next read must see the seeded value." | yes | passed |
| L20 | "Reset fixtures are always valid: an object with an integer `value` between 0 and 1,000,000." (rulings A3, A7) | partly (upper bound untested) | passed |
| L21 | "Reset is called repeatedly, and no earlier state may remain." | yes | passed |
| L22 | "There are no accounts, passwords, tokens, idempotency keys, or database requirements." | yes (requests carry none) | passed |
| L23 | "Limits ... 5 seconds per request" at the largest seeded value, 1,000,000: read and increment answer in under 2.5 s. | partly | passed |
| J1 | Job: "keep the stage in its own complete, buildable folder" (`stage-1/` with its own Dockerfile, RUN.md and source). | yes | passed |
| J2 | Job: "The repository is MIT licensed; use only dependencies whose licences allow that." | no | passed |
| J3 | Job repository check: only problems naming room.json, README.md or FACTORY.md are expected. | yes (`harness check`) | passed |

## Rulings

- **A1.** "The command" is one shell command line in `RUN.md`, run from `stage-1/` on a Linux host with Docker. It builds the image and starts the container, with the service reachable on the host at port 8080.
- **A2.** With `PORT` unset the service listens on 8080; with `PORT` set it listens on that port.
- **A3.** `value` is a JSON integer in every response (8, not 8.0 or "8").
- **A4.** The 1,000,000 cap applies to reset fixtures only. Increments past it keep adding exactly 1.
- **A5.** N concurrent increments from S return each of S+1 to S+N exactly once, and a later read returns S+N.
- **A6.** An empty body includes a POST with `Content-Length: 0` or with no `Content-Length` at all, with or without a `Content-Type`. A `{}` body must not break a reused connection.
- **A7.** The specification leaves invalid reset bodies, other increment bodies, extra fields, unknown paths and other methods undefined. No particular status is required. The service must keep serving and keep an integer counter. None of these is a ground to BLOCK beyond that.
