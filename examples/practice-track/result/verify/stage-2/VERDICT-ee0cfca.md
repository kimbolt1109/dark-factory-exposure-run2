# VERDICT PASS ee0cfca199110e4502f0962444457e32c8a97925

Stage 2. No problems found. Verified from a fresh clone at
`/mnt/c/bw/checks/verifier-s2-ee0cfca-clone`.

| Check | Result |
|---|---|
| Supplied checks, `harness run --track toy --stage 2 --mode isolated` | stage 1: 8/8, stage 2: 4/4; 0 skipped, 0 deselected. Out: `/mnt/c/bw/checks/verifier-s2-ee0cfca-harness` |
| Stage 2 probes, `verify/stage-2/probes.py` (unchanged since fbb4eab) | 14 rows run, 14 passed (U1 to U12, K1, K2). Out: `/mnt/c/bw/checks/verifier-s2-ee0cfca-probes` |
| Stage 1 probes against `stage-2/` | 23 rows run, 23 passed. L3 is a permission with no probe |
| Clean build | `docker build --no-cache` of `stage-2/` alone: exit 0 |
| Limits (2 CPUs, 3 GiB, no outbound network) | healthy 1.6 s after `docker run`; slowest API answer 0.139 s; page and assets under 100 clients 0.054 s |
| User interface | loaded, after click, after reload at 320, 390 and 1280 px with 7 and 1000000; screenshots read against `stage-2/DESIGN.md` and matching it. The failed-request state (not specified) was seen in the builder's 320 px render only |
| `stage-1/` | no difference from 50795a910ce6ef9f3189618e0c1ee8333a6fc7bb |
| K3, judged by hand | `LICENSE` is MIT; `go.mod` requires nothing; Go standard library (BSD-3-Clause); build image `golang:1.26-alpine`, final image `scratch`; no bundled fonts, images or third-party files |
| K4, `harness check --track toy` | 3 problems, all expected: `README.md`, `FACTORY.md`, `room.json` missing |
| Copied test material | none: the words shared with the stage 1 and 2 tests and `conftest.py`, outside the specifications, are ordinary language words (`expect`, `first`, `import`, `path`, `range`, `resolve`) |

No later stage's specification, tests or logs were opened. No containers were left running.
