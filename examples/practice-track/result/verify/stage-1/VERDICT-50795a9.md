# VERDICT PASS 50795a910ce6ef9f3189618e0c1ee8333a6fc7bb

Stage 1. No problems found. Verified from a fresh clone at
`/mnt/c/bw/checks/verifier-s1-50795a9-clone`.

| Check | Result |
|---|---|
| Supplied checks, `harness run --track toy --stage 1 --mode isolated` | stage 1 pass: 8 collected, 8 passed, 0 skipped, 0 deselected. Out: `/mnt/c/bw/checks/verifier-s1-50795a9-harness` |
| Probes, `verify/stage-1/probes.py` (unchanged since 3cc62e9) | 23 rows run, 23 passed. L3 is a permission with no probe. Out: `/mnt/c/bw/checks/verifier-s1-50795a9-probes` |
| Clean build | `docker build --no-cache` of `stage-1/` alone: exit 0 |
| Limits (2 CPUs, 3 GiB, no outbound network) | healthy 2.4 s after `docker run`; slowest answer 0.077 s; memory after load 6 MiB |
| J2, judged by hand | `LICENSE` is MIT; `go.mod` requires nothing; Go standard library (BSD-3-Clause); build image `golang:1.26-alpine`, final image `scratch` |
| J3, `harness check --track toy` | 3 problems, all expected: `README.md`, `FACTORY.md`, `room.json` missing |
| Copied test material | none: the only words shared with the stage 1 tests and `conftest.py`, outside the specification, are `import`, `path`, `range` |
| User interface | none in this stage |

The harness also prints "stage 2: fail" because no stage 2 is built. Its log was not opened and no
other stage's specification or tests were read. No containers were left running.
