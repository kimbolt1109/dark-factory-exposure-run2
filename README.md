# Exposure service, built by a four-seat Claude factory

Team: kimbolt1109 (solo). Track: Exposure, Dark Factory Hackathon (Starfield Labs x BAND).

[![event harness on a clean GitHub machine](https://github.com/kimbolt1109/dark-factory-exposure-run2/actions/workflows/harness.yml/badge.svg)](https://github.com/kimbolt1109/dark-factory-exposure-run2/actions/workflows/harness.yml)

[![The whole run: every tool call and message of the four seats on one timeline](docs/room.png)](https://kimbolt1109.github.io/dark-factory-exposure-run2/)

This service tells a company which of its deployments run software with a known vulnerability,
and picks the upgrades to make each day. Four Claude Code seats in one Band room built all four
stages in 19 h 04 min, for $90.47 of model time at list price. The human side sent four
messages into the room, one per stage, and nothing else.

**[Read the room](https://kimbolt1109.github.io/dark-factory-exposure-run2/)**: pick any point of the run and read what was said there. **[Watch the video](https://youtu.be/MOuUgGPidTM)** (3:42).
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
Delivery time runs from the first entry of a seat in the room to the last.

The event's supplied checks passed on the first revision of every stage. The verifier blocked all
four, and each was fixed and passed.

**Reading the scores.** All 64 quarters behind this table beat the starting policy, with scores from 10.3 to 65.2. The event says no quarter reaches 100. Stages 3 and 4 are harder: a release can require other packages, so closing one exposure may take several upgrades of one deployment on the same day. On fleets of the same size the starting policy loses four to five times as much there. Our planner removes more loss (52M and 56M a quarter, against 34M and 28M in stages 1 and 2) but a smaller share.

**Known fault.** When two ecosystems share a package name, stages 3 and 4 can answer
`POST /plans` with 500, and that quarter scores 0. It hit none of the quarters in the table. In 48
other plays of the accepted planners on GitHub it broke five: one of 24 in stage 3, and four of 24
in stage 4, on two of the eight quarters. A sixth play, in stage 3, broke because one answer took
over 1 s. The fault also broke one of metrics' own plays. FACTORY.md has the cause (section 11) and
the effect on the score (section 6).

This is the factory's second full run, in a new room and a new repository. The first is
public at https://github.com/kimbolt1109/dark-factory-exposure. FACTORY.md says what changed between them. By the human's mistake, files of the first run were still in the workspace, and lead printed two of them at the start: its operations log and its stage-1 message. The log holds commit hashes, repairs and results, but no code, planner design or specification text. It is in `evidence/`, and FACTORY.md section 2 says what it could have told lead.

## If you are judging

| Criterion | Where to look |
|---|---|
| Factory, generic | `mandates/`: four files, 427 to 540 words, that never mention this track. The event's own `harness check` searches them for the track's vocabulary, and the badge above runs it on every push (step "Repository check"). After the run, the same mandates had stages 1 and 2 of the event's practice track accepted, 27 and 34 minutes after each message, with six lines of each stage message changed. FACTORY.md section 9 says what that does not show |
| Factory, effective | the table above; `ledger/` has 163 rows, one per requirement, and lead marked 75 of them as covered by no supplied check (column Cover, N); verifier wrote a probe for each row; `verify/stage-N/verdicts/` has one file per verdict |
| Factory, reusable | [the recipe](FACTORY.md#stand-it-up-for-a-different-problem) opens FACTORY.md section 2; section 5 gives each design choice and what it cost, section 6 time and spend by stage and seat; `dispatch/` holds the four messages as sent |
| Exposure score | the quarters behind the table above: `table.md` in `measure/results/r1e-cand/`, `s2r1-cand/`, `s3r1-b/` and `s4r1-net/`, starting policy against our planner, with audits and response times; the 32 on GitHub are in [run 51059392370](https://github.com/kimbolt1109/dark-factory-exposure-run2/actions/runs/51059392370). The other folders hold the rounds behind each decision. Plays that timed out or were stopped are not all there; FACTORY.md section 8 names the one that met the known fault |
| Teamwork, collaboration | the next section; three moments in the room: [builder reports a gap in its own accepted work](https://kimbolt1109.github.io/dark-factory-exposure-run2/#8caf9996-9607-47e3-9541-bb8d6bb62e2e), [lead refuses metrics a waiver](https://kimbolt1109.github.io/dark-factory-exposure-run2/#3ac5a2c6-96d2-4dc5-baee-be9f73ae2cb7), [verifier sends a finding before its verdict](https://kimbolt1109.github.io/dark-factory-exposure-run2/#f9379661-6758-44c4-8b49-ce356b24697f). FACTORY.md section 4 has the four BLOCKs |
| Teamwork, autonomy | `room.json` holds four human messages, the ones in `dispatch/`. The human found the known fault above at 16:50, during stage 4, and told no seat, because a debugging hint is steering. FACTORY.md section 8 lists every human action, in the room and outside it |
| App | [try the page](https://kimbolt1109.github.io/dark-factory-exposure-run2/dashboard.html) with the token `opstok`; the section "The app"; `stage-4/DASHBOARD.md` and `stage-4/renders/`, each state at phone and desktop width |

## Who did the work

| Seat | Messages | Tool calls | Commits | Model spend | What it committed |
|---|---|---|---|---|---|
| lead | 73 | 412 | 52 | $15.12 | `ledger/`, `status.md` |
| builder | 54 | 763 | 21 | $27.60 | everything in `stage-1/` to `stage-4/` |
| verifier | 85 | 971 | 36 | $33.31 | `verify/`: probes and verdicts |
| metrics | 63 | 386 | 19 | $14.43 | `measure/`: models, quarters played, results |

Counted from `room.json` and the Git history. The human side sent 4 messages. Git shows seven of builder's 21 commits, `c8926d2` among them, under the repository's default author name, `factory seat`; `room.json` holds builder's own `git commit` call for each. No human committed anything under `stage-1/` to `stage-4/`.

## The app

**[Try the page](https://kimbolt1109.github.io/dark-factory-exposure-run2/dashboard.html)** with the token `opstok`; any other token shows the error state. It is the stage-4 page with a banner added, answered from recorded replies of a small test fleet. The human side made this copy after the run with `docs/make_demo.py`.

`GET /dashboard`, from stage 2 on: one page with no framework and no outside host. An operator
types the token, reads the fleet in five numbers, and sees which open exposures are overdue or
exploited. The state is spelled out as well as coloured. As the specification asks, the five
numbers always cover the whole fleet, the list holds the first 50 exposures, and one that is both
exploited and overdue shows `exploited`.

<img src="docs/dashboard.png" width="600" alt="Dashboard on a desktop screen, day 40 of a simulated quarter: 3112 open exposures, 283 overdue, 168 exploited, and the first rows of the list"> <img src="stage-4/renders/6-after-refresh-phone.png" width="190" alt="The same page on a phone: the totals in pairs, one card per exposure">

Left: day 40 of a quarter played with the event's simulator, filmed by the human side from a clone of this repository after the run; the cursor is drawn in. Right: builder's own phone render, on its small test fleet.

Builder rendered all six states at both widths in stage 2, and the page has not changed since: before opening ([desktop](stage-4/renders/1-initial-desktop.png), [phone](stage-4/renders/1-initial-phone.png)), wrong token ([desktop](stage-4/renders/2-error-desktop.png), [phone](stage-4/renders/2-error-phone.png)), nothing open ([desktop](stage-4/renders/3-loaded-none-desktop.png), [phone](stage-4/renders/3-loaded-none-phone.png)), loaded ([desktop](stage-4/renders/4-loaded-desktop.png), [phone](stage-4/renders/4-loaded-phone.png)), one ecosystem ([desktop](stage-4/renders/5-filter-heron-desktop.png), [phone](stage-4/renders/5-filter-heron-phone.png)) and refreshed ([desktop](stage-4/renders/6-after-refresh-desktop.png), [phone](stage-4/renders/6-after-refresh-phone.png)).
Verifier took its own screenshots of each state, last on the final stage-4 revision, and read
them against `stage-4/DASHBOARD.md`.

**The code.** `stage-4/app/` is about 3,700 lines of standard-library Python in 21 modules, the largest 714 lines. `stage-4/RUN.md` has a table of what each module is for. The last revision, `a6afc2e`, was made only for the next reader: it moved the read side of the state into `app/history.py`, and verifier compared all 45 functions before and after and found no body changed.

## Follow one requirement

Stage 2 lets a team freeze a deployment. The supplied tests never send a malformed
`deployment_id`.

| Time (KST) | Seat | What happened |
|---|---|---|
| 03:52 | lead | writes ledger row S2-23, with the specification sentence it comes from, and [sends it to all three seats](https://kimbolt1109.github.io/dark-factory-exposure-run2/#ff85ab05-5bcc-478b-a01c-52f060d19546) at 03:53 |
| 04:10 | verifier | commits one probe per ledger row ([`5478f75`](https://github.com/kimbolt1109/dark-factory-exposure-run2/commit/5478f75)): ["stage-2/ has not been opened"](https://kimbolt1109.github.io/dark-factory-exposure-run2/#74a1f361-5e34-42d3-900c-fbdbafa88048) |
| 05:27 | verifier | [`VERDICT BLOCK c37b61b`](https://kimbolt1109.github.io/dark-factory-exposure-run2/#b7919aae-c208-4757-8ac8-605f0c4c744c): `"deployment_id":"d1 x"` is answered with 404, expected 422 |
| 05:28 | lead | [accepts the BLOCK](https://kimbolt1109.github.io/dark-factory-exposure-run2/#04b1535b-c078-4dbc-ac94-148519f7be74) and asks for the same check on every other id in a request body |
| 05:48 | builder | commits [`c8926d2`](https://github.com/kimbolt1109/dark-factory-exposure-run2/commit/c8926d2), which fixes `POST /freezes` and `POST /tokens`, and [reports it](https://kimbolt1109.github.io/dark-factory-exposure-run2/#8ce740d3-7578-4216-8274-8d4325f6919f) at 05:56 |
| 06:44 | verifier | [`VERDICT PASS c8926d2`](https://kimbolt1109.github.io/dark-factory-exposure-run2/#de58e096-3a11-43ea-ba13-47486f847b64), on a fresh clone, with this row tested first |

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
| `docs/` | the room viewer, made by the human side after the run from `room.json` (`python docs/extract.py room.json . docs/run.json`), and the dashboard with recorded answers |
| `examples/practice-track/` | the same four mandates on the event's practice track: two small stages, tested after the run and not part of it |
| `evidence/` | the text of the first run's log that lead printed |
| `docs/deck.pdf` | the slides |
| `tools/` | three wrappers for Linux tools, the daemon launcher, the seats' Claude settings, and a check that no seat saw a later stage early |
| `.github/` | two checks on GitHub's machines, added by the human after the run: the event's harness on all four stages, and 8 new quarters per stage |

## Run a stage

`RUN.md` in each stage folder has the commands. For all four, from a kickoff checkout:

```sh
python -m harness run --track exposure --repo <clone> --all --mode isolated
```

To see the dashboard with data:

```sh
docker build -t exposure-stage4 stage-4
docker run --rm -d -p 8080:8080 -e PORT=8080 exposure-stage4
python -c "import sys; sys.argv=['x','http://127.0.0.1:8080','.']; exec(open('stage-4/tests/render_states.py').read().rsplit('run()',1)[0]); seed()"
```

Open http://127.0.0.1:8080/dashboard, type the token `opstok` and press Open. A new service is empty and knows no token, so the third line loads builder's small test fleet: three deployments, 15 open exposures, day 40.

## License

MIT. See `LICENSE`.
