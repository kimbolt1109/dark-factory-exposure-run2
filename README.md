# Exposure service, built by a four-seat Claude factory

Team: kimbolt1109 (solo). Track: Exposure, Dark Factory Hackathon (Starfield Labs x BAND).

[![event harness on a clean GitHub machine](https://github.com/kimbolt1109/dark-factory-exposure-run2/actions/workflows/harness.yml/badge.svg)](https://github.com/kimbolt1109/dark-factory-exposure-run2/actions/workflows/harness.yml)

[![The whole run: every tool call and message of the four seats on one timeline](docs/room.png)](https://kimbolt1109.github.io/dark-factory-exposure-run2/)

This service tells a company which of its deployments run software with a known vulnerability,
and picks the upgrades to make each day. Four Claude Code seats in one Band room built all four
stages in 19 h 04 min, for $90.47 of model time at list price. The only input from the human side
was four messages, one per stage.

**[Read the room](https://kimbolt1109.github.io/dark-factory-exposure-run2/)**: pick any point of the run and read what was said there. **[Watch the video](https://youtu.be/Nzk798wAOAE)** (3:36).
**[Slides](docs/deck.pdf)**

| Stage | Accepted revision | Verdicts | Mean score, metrics' 8 quarters | Mean score, 8 other quarters on GitHub |
|---|---|---|---|---|
| 1 | `4661317` | 1 BLOCK and 3 PASS | 46.8 | 48.0 |
| 2 | `80e3225` | 1 BLOCK and 2 PASS | 43.8 | 51.3 |
| 3 | `4b9769a` | 1 BLOCK and 4 PASS | 22.5 | 17.4 |
| 4 | `a6afc2e` | 1 BLOCK and 5 PASS | 19.8 | 17.4 |

A quarter is 90 simulated days. The score is the event's own `quarter_score` against our own build of the starting policy
(0 = no better, 100 = no loss). `harness run --all --mode isolated` on a fresh clone claims
all four stages, on our machine and [on a clean GitHub machine](https://github.com/kimbolt1109/dark-factory-exposure-run2/actions/workflows/harness.yml). The last column was
[played there too](https://github.com/kimbolt1109/dark-factory-exposure-run2/actions/workflows/quarters.yml), after the run, on seeds the factory never saw.
Delivery time runs from the first seat message to the last.

**Known fault.** When two ecosystems share a package name, stages 3 and 4 can answer
`POST /plans` with 500, and that quarter scores 0. It hit none of the quarters in the table. In 48
other plays on GitHub it broke five, and a sixth broke because one answer took over 1 s. FACTORY.md,
section 11, has the cause.

This is the factory's second full run, in a new room and a new repository. The first is
public at https://github.com/kimbolt1109/dark-factory-exposure. FACTORY.md says what changed
between them, and discloses two files of the first run that lead printed at the start.

## If you are judging

| Criterion | Where to look |
|---|---|
| Factory, generic | `mandates/`: four files, about 460 words each, that never mention this track. FACTORY.md section 9 says what is untested |
| Factory, effective | the table above; `ledger/` has one row per requirement, with the sentence it comes from, `verify/stage-N/verdicts/` one file per verdict |
| Factory, reusable | FACTORY.md section 2 is the recipe; `dispatch/` holds the four messages as sent |
| Exposure score | `measure/results/`: every quarter played, starting policy against candidate, with audits and response times |
| Teamwork, collaboration | FACTORY.md section 4: four BLOCKs that changed the work, and what seats caught in each other's messages |
| Teamwork, autonomy | `room.json`; FACTORY.md section 8 lists every human action, in the room and outside it |
| App | the next section; `stage-4/DASHBOARD.md` and `stage-4/renders/`, each state at phone and desktop width |

## The app

`GET /dashboard`, from stage 2 on: one page with no framework and no outside host. An operator
types the token, reads the fleet in five numbers, and sees which open exposures are overdue or
exploited. The state is spelled out as well as coloured.

<img src="stage-4/renders/6-after-refresh-desktop.png" width="600" alt="Dashboard on a desktop screen: five totals above the open exposures of one ecosystem"> <img src="stage-4/renders/6-after-refresh-phone.png" width="190" alt="The same page on a phone: the totals in pairs, one card per exposure">

Builder rendered all six states at both widths in stage 2, and the page has not changed since.
Verifier took its own screenshots of each state, last on the final stage-4 revision, and read
them against `stage-4/DASHBOARD.md`.

## Follow one requirement

Stage 2 lets a team freeze a deployment. The supplied tests never send a malformed
`deployment_id`.

| Time (KST) | Seat | What happened |
|---|---|---|
| 03:52 | lead | writes ledger row S2-23, with the specification sentence it comes from |
| 04:10 | verifier | commits one probe per ledger row (`5478f75`): "stage-2/ has not been opened" |
| 05:27 | verifier | `VERDICT BLOCK c37b61b`: `"deployment_id":"d1 x"` is answered with 404, expected 422 |
| 05:28 | lead | accepts the BLOCK and asks for the same check on every other id in a request body |
| 05:48 | builder | commits `c8926d2`, which fixes `POST /freezes` and `POST /tokens` |
| 06:44 | verifier | `VERDICT PASS c8926d2`, on a fresh clone, with this row tested first |

## What is in here

| Path | What it is |
|---|---|
| `FACTORY.md` | seats, setup, design choices and their cost, failures, every human action |
| `mandates/` | one generic mandate per seat |
| `dispatch/` | the four stage messages, as sent |
| `room.json` | the Band room, downloaded unchanged |
| `usage.json` | tokens per model, from `harness usage` |
| `stage-1/` to `stage-4/` | one complete service per stage: Dockerfile, RUN.md, source, tests |
| `ledger/`, `verify/`, `measure/`, `status.md` | what the seats wrote while they worked |
| `docs/` | the room viewer. The human side made it after the run from `room.json`: `python docs/extract.py room.json . docs/run.json` |
| `evidence/` | the text of the first run's log that lead printed |
| `docs/deck.pdf` | the slides |
| `tools/` | three wrappers for Linux tools, the daemon launcher, the seats' Claude settings, and a check that no seat saw a later stage early |
| `.github/` | two checks on GitHub's machines, added by the human after the run: the event's harness on all four stages, and 8 new quarters per stage |

## Run a stage

`RUN.md` in each stage folder has the commands. For all four, from a kickoff checkout:

```sh
python -m harness run --track exposure --repo <clone> --all --mode isolated
```

## License

MIT. See `LICENSE`.
