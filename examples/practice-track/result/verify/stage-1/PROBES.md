# Stage 1 probe list (verifier)

Written from the specification sentences in `ledger/stage-1.md`, before any stage code was seen.
One probe per ledger row. Automated probes are in `probes.py` (host side) and `client.py` (HTTP side).

Run, in Linux, against a fresh clone:

    python3 verify/stage-1/probes.py --clone <fresh clone> --out <new folder>

The service runs with `--cpus 2 --memory 3g` on a Docker `--internal` network (no outbound network).
The HTTP client runs in a second container on that network. L2 and J1 also use the host.
A time problem is any answer over half its limit: 2.5 s for a request, 5 s for reset, 30 s to become healthy.

| Row | Probe | Pass when |
|---|---|---|
| L1 | List `stage-1/`. | `Dockerfile`, `RUN.md` (at most 60 lines) and service source are all there. |
| L2 | Take the one command line in `RUN.md`, run it with `bash -c` from `stage-1/`, stdin closed, host port 8080 free. | `GET http://127.0.0.1:8080/health` answers 200 within 60 s. Exactly one command line is needed. |
| L3 | None. The sentence is a permission. | Not tested. |
| L4 | Fresh container: first read. Fresh container: first request is an increment. Seed 7, `docker restart`, read. | 0, then 1, then 0. |
| L5 | `PORT` unset, `PORT=8081`, `PORT=9123`, each called from another container. | Unset answers on 8080; set answers on that port and not on 8080. |
| L6 | `docker build --no-cache`, then time `docker run` to the first healthy answer. | Build succeeds; healthy within 30 s. |
| L7 | 2 CPUs, 3 GiB: 100 clients at once mixing all four endpoints; then a request while one keep-alive connection and one silent connection are held open. | Every request within 2.5 s, reset within 5 s, container still running. |
| L8 | Start on the internal network. Inspect the image's start command. | Healthy and serving with no outbound network; nothing is installed at start. |
| L9 | All four endpoints with no `Authorization` and no `Cookie`. | All succeed. |
| L10 | `Content-Type` of health, read and increment answers. | `application/json`, with no parameter or only `charset=utf-8`. |
| L11 | Seed 5, call health three times, read. | 200 `{"status":"ok"}`; value stays 5. |
| L12 | Seed 42, read 20 times. | 200 `{"value":42}` every time. |
| L13 | Seed 5, increment; seed 1000000, increment twice (A3, A4). | `{"value":6}`; 1000001, 1000002; JSON integers. |
| L14 | Seed 7, read the reset answer byte by byte, then read. | 204, no body bytes; then 7. |
| L15 | 1000 increments, 100 at once, each on its own connection, different client headers (A5). | Exactly S+1..S+1000 once each; later read S+1000. |
| L16 | Seed 7, increment, increment, read. | 8, 9, 9. |
| L17 | Increment with: `Content-Length: 0`; no `Content-Length`; each with and without `Content-Type` (JSON and form); `{}` with and without `Content-Type`; `{}` sent chunked. Then reuse the connection (A6). | Each answers 200 with the next value; the next request on the same connection answers correctly. |
| L18 | 20 identical increments, same headers including one `Idempotency-Key` and request id. | Each adds 1. |
| L19 | 500 times: reset on one connection, then read at once on another. | Read equals the seeded value every time. |
| L20 | Seed 0, 1, 999999, 1000000, with spaces in the JSON and with `charset=utf-8`. Then invalid bodies and unknown paths (A7). | Each reads back as that integer; after the invalid requests health is 200 and value is an integer. |
| L21 | Alternate high and low seeds with increments between; reset again right after 200 concurrent increments. | Every read after a reset is exactly the seed. |
| L22 | Inspect the image for volumes; one container alone; look for `Set-Cookie` or auth challenges. | No volume, no second service, no challenge or cookie. |
| L23 | Seed 1000000; 200 clients at once, 10 reads or increments each. | Every answer within 2.5 s; values correct. |
| J1 | Copy only `stage-1/` to an empty folder and build there. | Build succeeds. |
| J2 | Read `LICENSE`; list the base image and every declared dependency with its licence. | Repository is MIT; every dependency licence allows that use. Judged by hand. |
| J3 | `harness check` on the fresh clone. | Only problems naming `room.json`, `README.md` or `FACTORY.md`. |

Also done for every revision, outside the row probes: the supplied stage check in isolated mode, and
a search of `stage-1/` for names, constants or data that appear only in the supplied test materials.
