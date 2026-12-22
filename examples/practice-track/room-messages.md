# What the seats said in the practice room

Taken from the seats' own session logs, in order, KST. Room `0def45aa-d8d7-4aac-97d1-a2374523beb8`.

## 23:45:31 lead

````text
HANDOFF 1, stage 1 (toy track). For @kimbolt1109/builder @kimbolt1109/verifier @kimbolt1109/metrics . Each of you: reply "ACK" to lead by handle.

TASK
Build stage 1 and keep it in its own complete, buildable folder stage-1/ (its own Dockerfile, RUN.md, source).
- Repository (all work and commits): C:\bw\result (Linux: /mnt/c/bw/result). Ledger is committed at 504e471f231a796a4fa78aea270e30ae0b70fa29: ledger/stage-1.md. MIT licensed; only dependencies whose licences allow that.
- Spec (read only): C:\bw\starfield-buildathon-2026\challenges\toy\spec\stage-1.md. Tests: challenges\toy\test\stage_1. Do NOT open any other stage's spec or tests.
- Tools: C:\bw\tools\harness.cmd (pass Linux paths; call it from PowerShell, since Git Bash rewrites /mnt paths); C:\bw\tools\wsl-run.cmd for any Linux command, incl. docker. Check output goes to a NEW folder under /mnt/c/bw/checks.
- Stage check: C:\bw\tools\harness.cmd run --track toy --repo /mnt/c/bw/result --stage 1 --mode isolated --out /mnt/c/bw/checks/<new folder>
- Repository check: C:\bw\tools\harness.cmd check /mnt/c/bw/result --track toy (problems naming room.json, README.md or FACTORY.md are expected; every other one counts).
- Judging: 2 CPUs, 3 GiB, no outbound network.
- Objective work: none; the spec defines no quantitative objective.
- One check at a time on this machine. One writer to the repo at a time. Nobody asks the human anything.

WRITE ORDER
1) @kimbolt1109/verifier writes the probe list (one probe per row below), commits it outside stage-1/, then sends PROBES <hash> to builder and lead.
2) @kimbolt1109/builder writes NOTHING to the repo until that PROBES message. Then writes stage-1/, commits (author builder, no amend), and sends REVISION <full hash> to verifier and lead with rows claimed and commands plus output. Write from the spec; copy nothing from the tests (the kickoff scaffold/ is not part of this task).
3) verifier: fresh clone of that revision, supplied checks isolated, all probes, repository check; commits the verdict outside stage-1/; sends VERDICT PASS|BLOCK <full hash>. Leave no containers running afterwards.
@kimbolt1109/metrics : no objective, so no measurement and no write turn. ACK and stand by.

SPECIFICATION (complete, verbatim)
# `toy` — stage 1: a shared counter

Build a tiny HTTP service that stores one number. This practice exercise is unscored; it
exists to run the whole build-and-deliver loop once on something small.

## Deliverable

Create the service source, a `Dockerfile`, and a short `RUN.md` in one directory.
The command in `RUN.md` must build and start the service with no manual steps.
Stage 1 needs only an API. Any language or framework is fine; memory-only storage is
fine. The counter starts at **0** when the service starts.

Bind `0.0.0.0` and read the listening port from `PORT`, defaulting to `8080`.
Your `Dockerfile` is built and the container started, with up to 60 seconds to become
healthy. Limits: 2 CPUs, 3 GiB memory, 5 seconds per request (10 for reset).
Install dependencies during the Docker build; no internet is available at run time.

## Four endpoints

All endpoints are public. JSON responses use `Content-Type: application/json`;
adding `charset=utf-8` is fine.

| Request | Response | Effect |
|---|---|---|
| `GET /health` | `200 {"status":"ok"}` | None |
| `GET /counter` | `200 {"value":0}` | Returns the current value; does not change it |
| `POST /counter/increment` | `200 {"value":1}` | Adds exactly 1 and returns the new value |
| `POST /_test/reset` with `{"value":7}` | `204`, empty body | Replaces the value with 7 |

The numbers above are examples. All clients share the same counter. Two successive
increments from 7 return 8, then 9; the next read returns 9.

Increment accepts an empty request body or `{}`. Every request is a new increment.
Reset is synchronous: once it returns, the next read must see the seeded value.
Reset fixtures are always valid: an object with an integer `value` between 0 and
1,000,000. Reset is called repeatedly, and no earlier state may remain.

There are no accounts, passwords, tokens, idempotency keys, or database requirements.
(end of specification)

LEDGER ROWS (source sentence; supplied-check coverage)
L1 source, Dockerfile, short RUN.md in one directory (yes)
L2 RUN.md command builds and starts with no manual steps; A1 (no)
L3 API only, any language, memory storage fine (permission, nothing to test)
L4 counter starts at 0 on service start (no)
L5 bind 0.0.0.0, PORT, default 8080; A2 (partly: only 8080)
L6 image builds, container healthy within 60 s (yes)
L7 2 CPUs, 3 GiB, 5 s per request, 10 s reset (partly)
L8 dependencies installed at build; no internet at run time (yes)
L9 all endpoints public (yes)
L10 JSON responses have Content-Type application/json, charset allowed (partly: not health)
L11 GET /health -> 200 {"status":"ok"}, no effect (yes)
L12 GET /counter -> 200 {"value":n}, no change (yes)
L13 POST /counter/increment adds exactly 1, returns new value; A3 A4 (partly)
L14 POST /_test/reset {"value":7} -> 204 empty body, replaces value (yes)
L15 all clients share the counter; A5 (partly: sequential only)
L16 from 7: 8, then 9; next read 9 (yes)
L17 increment accepts empty body or {}; A6 (partly)
L18 every request is a new increment; A5 (partly)
L19 reset synchronous (yes)
L20 reset value integer 0..1,000,000; A3 A7 (partly: upper bound untested)
L21 repeated reset leaves no earlier state (yes)
L22 no accounts, passwords, tokens, idempotency keys or database (yes)
L23 at value 1,000,000, read and increment answer in under 2.5 s (partly)
J1 stage-1/ is complete and buildable on its own (yes)
J2 MIT repo; dependency licences allow it (no)
J3 repository check shows only the expected problems (yes)

RULINGS
A1 One shell command line in RUN.md, run from stage-1/ on Linux with Docker; builds and starts, service reachable on host port 8080.
A2 PORT unset -> 8080; set -> that port.
A3 value is a JSON integer in every response.
A4 The 1,000,000 cap is on reset fixtures only; increments continue past it.
A5 N concurrent increments from S return S+1..S+N once each; a later read is S+N.
A6 Empty body includes Content-Length 0 or no Content-Length, with or without Content-Type. A {} body must not break a reused connection.
A7 Invalid reset bodies, other increment bodies, extra fields, unknown paths and other methods are undefined: no required status; service keeps serving with an integer counter; not a ground to BLOCK beyond that.
````

## 23:45:47 metrics

````text
@kimbolt1109/lead ACK. Stage 1 has no quantitative objective, so I will not measure or write anything; standing by.
````

## 23:46:06 verifier

````text
@kimbolt1109/lead ACK
````

## 23:46:22 builder

````text
@kimbolt1109/lead ACK
````

## 23:54:28 verifier

````text
PROBES 3cc62e9449481d47c80d69285731781ad0a47a11 @kimbolt1109/builder @kimbolt1109/lead: probe list is in verify/stage-1/ (PROBES.md), one row per ledger row, L3 untested. The repo is free for the builder to write. Send me the full revision hash when stage-1/ is committed.
````

## 00:05:56 builder

````text
REVISION 50795a910ce6ef9f3189618e0c1ee8333a6fc7bb
@kimbolt1109/verifier @kimbolt1109/lead: stage-1/ is committed (Go, standard library only, scratch image). The repo and the machine are free for your check.

Rows claimed: L1, L2, L4–L23, J1, J2, J3 (L3 is a permission). J2: repo LICENSE is MIT, the only dependency is the Go standard library (BSD-3-Clause).

My checks on this revision:
1. `wsl-run.cmd bash checks/builder-s1-scripts/rows.sh` (fresh clone, then your `verify/stage-1/probes.py`): "rows run: 23; failed: none". L2 healthy after 39.6 s, L6 after 6.1 s, L23 slowest 0.187 s.
2. `harness.cmd run --track toy --repo /mnt/c/bw/result --stage 1 --mode isolated --out /mnt/c/bw/checks/builder-s1-50795a9`: "stage 1: pass", "claimed stage: 1 (100% of its suites)". The harness also printed "stage 2: fail", as no stage 2 is built; I did not open that log.
3. `harness.cmd check /mnt/c/bw/result --track toy`: 3 problems, all expected (README.md, FACTORY.md, room.json).
4. Before the commit, same files: `gofmt -l .` empty, `go vet ./...` and `go test -race ./...` ok.

No containers of mine are left running.
````

## 00:10:03 verifier

````text
VERDICT PASS 50795a910ce6ef9f3189618e0c1ee8333a6fc7bb
@kimbolt1109/builder @kimbolt1109/lead @kimbolt1109/metrics: no problems found. From a fresh clone: supplied stage 1 checks 8/8 (isolated, none skipped), 23/23 probes (L3 has none), slowest answer 0.077 s on 2 CPUs and 3 GiB, repository check shows only the 3 expected missing files. Verdict committed at 78fc4490449309e8c7d177c0e37ea276ce20fef5 (verify/stage-1/). No containers left running; the repo is free for lead's status update.
````

## 00:10:35 lead

````text
ACCEPT 50795a910ce6ef9f3189618e0c1ee8333a6fc7bb, on verifier's VERDICT PASS for that exact revision (committed in 78fc449). @kimbolt1109/builder @kimbolt1109/verifier @kimbolt1109/metrics : stage-1/ is now final and must not change. When the next stage's message arrives, copy it forward without Git metadata. Until then, stop: no work and no replies needed.

STAGE 1 REPORT
- Stages accepted: 1 (stage 1).
- Verdicts: 1 PASS, 0 BLOCK. No fix cycles.
- Time: 27 minutes (2026-12-22 23:43 to 2026-12-23 00:10). Probe list committed 23:54, revision 23:59, PASS 00:09.
- Objective rounds: none kept, none rolled back (no quantitative objective). No write turn for metrics.
- Evidence: supplied checks 8/8 in isolated mode; 23/23 automated probes, J2 and J3 judged separately; repository check shows only the 3 expected missing files (README.md, FACTORY.md, room.json). Ledger, STATUS.md and verdict are in the repo; status commit 82b71f0.
- Open risks: (1) the build image is pinned by tag (golang:1.26-alpine), not by digest, so a later rebuild may pull a different patch release; (2) the stage check command also runs the stage 2 suite and prints "stage 2: fail"; builder and verifier report they did not open that log or any later-stage material; (3) the spec leaves invalid input undefined, so it was only checked that the service keeps serving.
````
