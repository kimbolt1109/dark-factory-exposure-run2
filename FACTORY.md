# FACTORY.md: four-seat Claude factory (second run)

Four stage messages in, four stages out: a four-seat factory in one Band room. It checks
each revision against the specification, requirement by requirement, before it tries to
improve the measured objective: the ledger has one row per requirement, with the sentence it
comes from, and the probes are written from those rows. It keeps an improvement only when no
measured run gets worse.

This repository is the factory's second full run on the exposure track. The first run is
kept unchanged at https://github.com/kimbolt1109/dark-factory-exposure. Section 2 lists
what changed between the runs and why; every change is generic (no track vocabulary).
This does not guarantee full compliance; section 11 lists what the band accepted.

## 1. Seats

| Seat | Harness | Model | Effort | Band settings | Owns | Never does |
|---|---|---|---|---|---|---|
| lead | Claude Code | `claude-sonnet-5-5` | high | Auto permission mode; instructions file `mandates/lead.md` | ledger, rulings, assignments, acceptance, objective rounds, time keeping, stage reports | writes product code |
| builder | Claude Code | `claude-sonnet-5-5` | high | Auto; `mandates/builder.md` | all product code; reference strategy kept as fallback | accepts its own work |
| verifier | Claude Code | `claude-sonnet-5-5` | high | Auto; `mandates/verifier.md` | probe lists written from spec sentences before code, isolated and clean-clone runs, UI checks, PASS/BLOCK on an exact revision | edits product code |
| metrics | Claude Code | `claude-sonnet-5-5` | high | Auto; `mandates/metrics.md` | paired measurement against the starting policy, audits, latency | edits product code (one write turn in stage 3, from which nothing was committed to the product) |

Every seat: working directory = this repository, "Use my Claude setup" with a separate,
clean Claude configuration folder (section 7), environment allowlist `PATH`,
`CLAUDE_CONFIG_DIR` and `CLAUDE_CODE_DISABLE_AUTO_MEMORY`, public directory off.

## 2. Standing it up

1. Windows 11 with WSL2 (Ubuntu 24.04), Docker Desktop 4.69.0 (engine 29.4.0), Python,
   Git and Band Desktop. All four seats are Windows-native Claude Code sessions.
2. Three wrapper tools let the seats use Linux tooling. They are in `tools/` and were
   written before the first run:
   - `harness.cmd` runs the event harness in a WSL venv.
   - `wsl-run.cmd` runs any Linux command, including docker.
   - `usage.cmd` runs `harness usage` with Windows Python, because the harness matches the
     workspace path as text.
3. The Band daemon was started from `tools/start-clean-daemon.ps1`, which sets the clean
   configuration folder and disables auto memory (`CLAUDE_CODE_DISABLE_AUTO_MEMORY=1`). It
   was launched detached from any agent session.
4. The dispatches, verbatim, are in `dispatch/stage-1.txt` to `dispatch/stage-4.txt`.
   Each went to `@lead` only after lead had posted the previous stage's report and every
   seat was idle. They were sent at 02:27, 03:51, 07:38 and 15:33 KST on 2026-12-22.
5. Packaging: after the band stopped, `usage.json` came from `harness usage`, and
   `room.json` was downloaded unchanged from Band Desktop (room menu > Transcript >
   Download > Full transcript; room `bc013e0f-5134-4d0e-b6b3-fe13f85a1d9d`, 7,009 messages).

### A fresh start for the second run

- New room, new result repository, empty seat history: before the run, the first run's
  repository moved out of the workspace root (`C:\bw`) and the seats' session transcripts
  out of their configuration folder, so no seat started with them. Auto memory stays off.
- **One file did carry over, by the human's mistake.** The first run's operations log
  (`RUNBOOK.md`) was still in the workspace root, `C:\bw`. At 02:27:37, seven seconds after
  the stage-1 message, lead listed the workspace and printed the whole log, 67 lines. The log
  holds the first run's commit hashes, Docker repairs, packaging steps, one BLOCK cause, how
  much its stage-1 planner had gained (50% to 64% less loss) and one slow stage-3 import. It
  holds no planner design, no code and no text from a specification. The exact text is in
  `evidence/runbook-as-read-by-lead.md`, and `room.json` holds the call and its output.
  No other seat opened it, and no later message, command or commit of any seat refers to it
  (we searched all four transcripts). We cannot prove that it had no influence. The human
  moved the log and the unsent dispatches out of `C:\bw` at 13:12.
- The first commit, `e4dbe73` (author `factory-setup`), holds the MIT licence, line-ending
  rules and the four mandates. Nothing else was in the repository when stage 1 was sent.

### What changed from the first run, and why

Each change answers a limit the first run's FACTORY.md recorded.

| First-run limit | Change for this run | Where |
|---|---|---|
| The factory had no clock; objective boxes overran | lead records the start time of every stage, round and fix cycle in `status.md` and closes each round at its box; a measurement still running at the end decides nothing | `mandates/lead.md` |
| A better stage-3 candidate (15/15 seeds) was rolled back against a self-imposed 300 ms target stricter than the spec | a candidate is rejected for latency only when a response it changes takes more than half the spec's limit; slowness the current default shows as well is a reported risk. lead adopts on better-or-equal on every measured run, no audit failure and a verifier PASS, and adds no target stricter than the mandates and the spec | `mandates/metrics.md`, `mandates/lead.md` |
| A candidate's loss depended on host load (clock-based cutoffs) | slower computation is bounded by an operation count, sized for half the time limit at the spec's maximum data; nothing is decided by the clock, so the same inputs give the same output under any load | `mandates/builder.md` |
| 15 parallel runs overloaded the host; stage 4 used fewer seeds than asked | metrics never runs more at once than the job allows; every dispatch asks for at least 8 fresh seeds of the default size, at least 2 per profile, at most 4 quarters at once | `mandates/metrics.md`, `dispatch/` |
| Stages 1-2 were checked in the harness's default mode | every stage check in every dispatch names `--mode isolated` | `dispatch/` |
| Objective boxes were 30 minutes | 45 minutes for stages 1-2 (one round each), 60-minute rounds for stage 3 (up to 2) and stage 4 (up to 5) | `dispatch/` |

### Stand it up for a different problem

Nothing below names this track. Only the dispatch changes from one problem to the next.
The wrappers in `tools/` assume this host layout: the result repository at `C:\bw\result`,
the wrappers in `C:\bw\tools`, the kickoff checkout at `C:\bw\starfield-buildathon-2026`,
WSL `Ubuntu-24.04` with Docker integration, and the event harness installed in
`/root/venv` inside it. Keep that layout, or change the paths in the wrappers and in the
dispatch.

1. Install Band Desktop, Claude Code, Git and Docker. On Windows, put the Linux tools
   behind wrappers like those in `tools/`.
2. Make a clean Claude configuration folder for the seats. Put a `settings.json` like
   `tools/seat-claude-settings.json` in it, then log in once with `CLAUDE_CONFIG_DIR`
   pointing at that folder.
3. Start the Band daemon from `tools/start-clean-daemon.ps1`, or the same environment
   variables in any shell: `CLAUDE_CONFIG_DIR`, `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1`.
   Start it detached, not as a child of an agent session.
4. In Band Desktop, create four seats named `lead`, `builder`, `verifier` and `metrics`.
   Each one is Claude Code, `claude-sonnet-5-5`, effort high, Auto permission mode, with
   instructions file `mandates/<seat>.md`, working directory = your result repository,
   and environment allowlist `PATH`, `CLAUDE_CONFIG_DIR`, `CLAUDE_CODE_DISABLE_AUTO_MEMORY`.
5. Create one room, add the four seats, and send nothing else to it.
6. For stage 1, copy `dispatch/stage-1.txt`. For later stages, copy `dispatch/stage-3.txt`,
   which adds the copy-forward line (start from the accepted previous folder and leave
   earlier folders alone) and the write-turn rule. In either case change only the
   problem lines: the spec path, the stage check command, the folder layout, the judging
   environment and the objective rule. Send it to `@lead`. Send the next stage only after
   lead has posted the stage report.
7. After the last stage, download the room (`room.json`), produce `usage.json`, and write
   this file from the ledger, the verdicts and `status.md`.

## 3. How work flows

Each stage runs in this order:
1. lead writes the ledger: one row per requirement, each with the specification sentence it
   comes from and a ruling where that sentence is open.
2. builder builds while verifier writes its probe list, both from the spec and the
   rulings, before any code exists. Later findings add regression probes to the list.
3. verifier runs a VERDICT on an exact revision.
4. lead ACCEPTs.
5. Objective rounds run in timed boxes: one 45-minute round for stages 1-2, up to two
   60-minute rounds for stage 3, up to 5 for stage 4. Each candidate needs a
   verifier PASS on its exact revision and a metrics MEASURE before lead adopts it.
6. The accepted folder is copied forward without its Git metadata.

Messages carry headers: HANDOFF, ACK, REVISION, VERDICT, MEASURE, ACCEPT. Outside the
service folders the seats commit `ledger/`, `verify/`, `measure/` and `status.md`.

## 4. How the factory catches and recovers from bad work

**The verifier's gate.** Verdicts are in `verify/stage-N/verdicts/`, one file per revision,
each with the specification sentence, a reproduction, and expected against observed.

| Stage | Blocked revision | What was wrong | Fixed in |
|---|---|---|---|
| 1 | `761cfe0`, 02:57 | the export answered in 0.47 to 0.60 s with 180,000 open exposures; the verifier's bar is 0.5 s, half the specification's limit | `0a2f35b`, PASS 03:04 |
| 2 | `c37b61b`, 05:27 | (1) the export took 0.55 s on data the accepted stage 1 answered in 0.19 s; (2) `POST /freezes` answered a malformed `deployment_id` with 404 instead of 422 | `c8926d2`, PASS 06:44 |
| 3 | `8b02576`, 11:01 | (1) one unit test had the name and data of a supplied sample test; (2) the planner was about three times slower than stage 2 on stage-2 data, 0.84 s at worst | `d6b5310`, PASS 12:25 |
| 4 | `c8281c3`, 17:32 | the first read of what was known on a past day took 0.64 to 1.68 s with 178,000 open exposures; the limit is 1 s | `7e3a946`, PASS 18:36 |

The supplied checks passed on every one of those blocked revisions.

**What the seats caught outside a verdict.**

- 04:10: builder told lead that a ledger ruling had the ecosystems in the wrong order. Lead:
  "My ledger text was wrong." The ruling was corrected 16 seconds later.
- 05:56: lead looked up the hash in builder's revision message, found no such commit, and
  posted the real one 10 seconds later. The verdict then rested on a revision that exists.
- 12:26: after the first stage-3 PASS, builder reported a gap in its own work: a crafted
  import document could make a later export invalid. Lead ordered the fix first; `60da1c6`
  passed before the next measurement started.
- 13:47: metrics was about to judge a strategy on the eight quarters it had tuned it on.
  Lead: "the 8 seeds you tune on are not fresh", and required eight new ones.
- 13:57: metrics' best strategy was better on seven of eight quarters and slightly worse on
  one. It asked lead to waive the every-quarter rule. Lead: "no waiver. The adoption rule
  [...] is the mandate I work under". The strategy stays in the repository as an unadopted
  proposal, `measure/candidates/group_phase.patch`.
- 17:16: verifier sent builder the slow stage-4 reads as a finding, before its verdict.
  Builder reproduced them in two minutes and posted the fix at 17:23. The BLOCK followed at
  17:32, when the rest of the checks had finished, so the fix cost no extra waiting. The same
  reads then took at most 0.28 s.
- 20:46: the last stage-4 revision, `a6afc2e`, was a clean-up an hour before the finish time.
  Verifier compared the syntax trees of all 45 functions of the split module, found none
  changed, and timed the old and the new image side by side before it passed the revision.

**The objective gate.** A candidate needs a verifier PASS on its exact revision, clean audits
on every play, the same result for the same seed, and a better score than the current
strategy on the same fresh quarters. A rolled-back candidate is reverted in a new commit, and
builder and lead both check that the accepted folder is identical afterwards.

| Stage | Round | Candidate | Measured | Outcome |
|---|---|---|---|---|
| 1 | 1 | rank by net gain (`b060d1e`) | better on 8 of 8 quarters | kept, shipped as `4661317` |
| 2 | 1 | the same idea with slots (`80e3225`) | better on 8 of 8 | kept |
| 3 | 1 | the same idea with requirements (`4b9769a`) | better on 8 of 8; repeat runs identical | kept |
| 3 | 2 | re-rank sets by gain per slot (`a60bf11`) | equal on 6, worse on 2 | rolled back in `351cbea` |
| 3 | 2, metrics' write turn | open slots by the total gain of a group (scratch only) | better on 7, worse on 1 | not adopted, no commit in `stage-3/` |
| 4 | 1 | the stage-3 idea, leaving accepted exposures off (`92fa269`) | better on 8 of 8; repeat runs identical | kept; the final `a6afc2e` only moves its code |
| 4 | 2 | metrics' stage-3 idea again: open slots by the total gain of a group (scratch only) | better on 7, worse on 1 | not adopted, though its mean score was 25.2 against 19.8 |

**Stop the line.** Five BLOCKs on one stage stop the run. No stage had more than one.

**Recovery.** Every accepted stage keeps the starting policy selectable
(`PLANNER_STRATEGY=reference`), and `status.md` names the revision to fall back to.

## 5. Design choices and what they cost

| Choice | Why | What it cost |
|---|---|---|
| A verifier that never edits code | builder cannot pass its own work | $33.31, 37% of the run |
| Probes written from the specification before code exists | the supplied checks passed on every blocked revision, so they cannot be the gate | the first verdict came 30 min (stage 1), 1 h 37 min (stage 2), 3 h 23 min (stage 3) and 1 h 59 min (stage 4) after the stage message |
| A bar at half the time limit | the judges' machine may be slower than ours | all four first BLOCKs were partly or wholly about time |
| A seat that only measures | improvement runs beside checking, and the seat with the idea does not decide on it | $14.43, 16% of the run |
| Operation counts instead of a clock | the same quarter gives the same plan on a busy machine | the largest quarters stop at the bound: up to 0.07% more loss than without it on the starting policy (verdict `8b02576`) |
| A change ships only if no measured quarter gets worse | a good average can hide a regression | the group strategy stayed out twice. In stage 4 its mean score was 25.2, against 19.8 for the planner that shipped |
| One timing run at a time | timings on a shared machine are otherwise worthless | seats wait for each other; most of stage 2 and 3 was the verifier's queue |
| Sonnet 5.5 for all four seats, effort high | one model, one price row, no routing | $90.47 at list price for the whole run |

## 6. Measured time and spend (submitted run)

First seat message 02:27:33, last 21:31:58 KST: 19 h 04 min.

| Stage | Message sent | Last ACCEPT | Elapsed | Spend | Share |
|---|---|---|---|---|---|
| 1 | 02:27:28 | 03:48:54 | 1 h 21 min | $11.91 | 13% |
| 2 | 03:50:56 | 07:23:43 | 3 h 33 min | $18.45 | 20% |
| 3 | 07:38:21 | 15:31:03 | 7 h 53 min | $32.12 | 36% |
| 4 | 15:32:43 | 21:30:39 | 5 h 58 min | $27.99 | 31% |

| Seat | Model | Input | Cache write | Cache read | Output | Spend |
|---|---|---|---|---|---|---|
| lead | claude-sonnet-5-5 | 1,234 | 1,461,391 | 85,207,009 | 294,664 | $15.12 |
| builder | claude-sonnet-5-5 | 1,732 | 2,023,059 | 152,765,596 | 726,721 | $27.60 |
| verifier | claude-sonnet-5-5 | 2,022 | 2,019,274 | 192,782,711 | 897,823 | $33.31 |
| metrics | claude-sonnet-5-5 | 1,058 | 1,462,897 | 83,848,359 | 239,047 | $14.43 |
| total | | 6,046 | 6,966,621 | 514,603,675 | 2,158,255 | $90.47 |

Tokens come from the seats' own session logs, each assistant message counted once, as
`harness usage` counts them; `usage.json` holds the totals. Spend is those tokens at the
harness's list prices. It is not an invoice.

Band's own counter for the room shows $97.02. Our first run took 20 h 37 min and $71.88, counted
the same way as the tables above.

**Played again elsewhere.** Metrics chose its own seeds, so after the run the human played 8
others per stage on GitHub's machines, with a script that is not the band's
(`.github/quarters.py`): all 32 beat the
starting policy, with mean scores of 48.0, 51.3, 17.4 and 17.4 for stages 1 to 4, and none met
the fault in section 11. We had played the same 32 quarters once before, during stage 4, on
other GitHub machines: every score came out identical.

## 7. What each seat loaded

The seats ran from a separate Claude configuration folder, not the user's own:
- Its `settings.json` disables claude.ai connectors and bundled skills, and turns off
  every remaining skill by override.
- Auto memory was off, and no CLAUDE.md exists in the working directory or its parents.
- The first run's seat transcripts were moved out of that folder before this run.

## 8. What went wrong, and every human action

Times are KST on 2026-12-22. "The human" means the human side: the entrant, and a separate
Claude Code session working for them outside the room. That session edited the mandates, wrote
and sent the stage messages, kept the machine running, and made the packaging, viewer, deck
and video. It had no seat, and its spend is not in section 6.

**In the room**, the human added the four seats and sent four stage messages, listed in
section 2. Nothing else: no answer, approval, hint or rerun.

**Outside the room, before the run:** moved the first run's repository and transcripts away,
edited the four mandates (section 2), committed them as `factory-setup`, and started the Band
daemon and an idle Ubuntu session.

**Outside the room, during the run:**

- 13:12: moved the first run's log, the unsent dispatches and notes out of `C:\bw` after
  finding that lead had printed the log (section 2).
- 13:22 to 13:30: ran a comparison of both runs' stage 1 on the same machine, at the lowest
  priority, while metrics was measuring. Metrics recorded one slow answer (0.546 s) in that
  window and treated it as load noise. The human then stopped and later ran comparisons only
  while no seat was measuring.
- From 13:28: recorded the room's window for the video and wrote the presentation.
- 13:25 to 14:03: edited the stage-4 message before sending it (`dispatch/stage-4.txt`). It
  allows up to five objective rounds instead of three, inside a fixed finish time; asks
  metrics to prepare candidates while the stage is built; asks for functional probes before
  timing repeats; and quotes the event's App criterion and gives builder a pass over the
  interface and code. None of the lines names a design or changes a mandate.
- 14:15 to 14:45, during the verifier's last confirmation of stage 3: filmed the room's window,
  rendered drafts, generated narration and tried out the packaging, on the same machine. The
  machine was already at 71 to 100% load from other projects. The verifier's three timing
  repeats missed its 0.5 s bar in that window, and the accepted image, run beside them, missed
  it the same way.
- From 15:36, while stage 4 was built: more filming (scrolling the Band window, nothing typed),
  trial runs of the packaging, and at 16:08 a trial download of the room. Metrics lost 4 of 8
  model plays to time-outs between 15:41 and 15:50; that load may have contributed.
- 16:15 to 16:23: rendered video scenes and filmed the dashboard from a copy of the first
  stage-4 revision, while verifier ran functional probes and said it made no timing claims.
- From 16:33: played quarters of both runs and the event's harness on GitHub's machines, from
  a private copy of the stage folders. This is how the human found the planner fault below.
  Nothing from it was sent to the seats.
- 17:07 and 17:08: rendered the deck and one video still between two of verifier's timing runs.
- 17:24, 17:33 and 18:17: one video still, one draft of the deck and three short processor
  measurements, seconds each, while verifier checked `7e3a946`. From 17:46 the entrant also
  used another Claude Code session on this machine, for unrelated work.
- 18:55 to 19:14: agents that checked this file for the human ran on the same machine and took
  about a fifth of the processor while verifier timed `46f526e`. Verifier noticed the load and
  asked metrics, who had stopped long before. The human then stopped the agents. Lead ruled
  that timing inconclusive and kept the one from before.
- 19:53 to 19:56: tried out the packaging at idle priority on the 16:08 room download, while
  verifier ran functional checks of `92fa269`. Claude Code stopped it when memory ran low.

**After the band stopped:** downloaded the room, produced `usage.json`, wrote README.md and
this file, and added `dispatch/`, `tools/`, `evidence/`, `docs/` and `.github/` (two checks on
GitHub's machines). These are the commits by `kimbolt1109` on top of the band's history; no
file in a stage folder, `mandates/`, `ledger/`, `verify/` or `measure/` was touched.

**No seat saw a later stage early.** `python tools/later_spec_check.py room.json KIT`, with KIT
a checkout of the event's repository, compares every event in the room with the
specification, checks and simulator of each stage that had not been sent yet. It finds none.
On our first run's room the same check finds the one slip we know of there, two lines of a
later specification in a search result.

**What went wrong:**

- The first run's log was readable from the workspace (above).
- The accepted stage 3 has a planner fault that no seat met: `POST /plans` can answer 500
  when two ecosystems share a package name (section 11). The human found it at 16:50, during
  stage 4, by replaying quarters on GitHub's machines, and did not tell the seats, because a
  debugging hint is steering. Stage 4 as accepted still has it.
- Another project on the same machine used most of the processor from about 04:37 to 11:00.
  Lead ruled that a miss seen only under that load is a disclosure and a miss on a quiet
  machine is a BLOCK, so stages 2 and 3 took longer to verify.
- Seven builder commits carry the repository's default author name, `factory seat`:
  `c8926d2`, `80e3225`, `886ba6e`, `8b02576`, `d6b5310`, `60da1c6` and `4b9769a`.
- Lead sent a few stray messages (02:31, single letters around 04:37, "test" at 12:32) and
  corrected some clock times it had written without reading the clock.
- At 12:32 two checks ran at once for about a minute, against the one-check rule.
- The last confirmation of stage 3 took 87 minutes (14:02 to 15:29) against a planned 18,
  because its timing repeats ran on the loaded machine. The stage-4 message waited for it.

## 9. Genericity

The mandates contain no track vocabulary; the changes for this run (section 2) are about
time limits, measurement and adoption, not about exposure. We did not run them on another
track before the deadline, so genericity is untested beyond that. On a problem with no
quantitative objective, the metrics seat measures "any quantitative objective the
specification defines" (`mandates/metrics.md`), so it is left with timing responses at the
stated data limits and running any supplied audit.

## 10. Reused tools and credits

- Reused tools: the three wrapper scripts in `tools/`, the daemon launcher
  `tools/start-clean-daemon.ps1` and the seats' Claude settings
  `tools/seat-claude-settings.json`. All were written before the first run; none is
  service code. `tools/later_spec_check.py` was written after stage 4 was sent.
- Ideas credited: a requirements ledger with a verifier that writes probes before seeing
  code, and a stop after five BLOCKs; rendered UI review; the participant guide's own
  scoring recipe for the measurement seat.

## 11. Known limits

- **Planner fault, stages 3 and 4.** `_Plan.meets` in `app/planner/reference.py` compares
  a requirement with every release of the same package name and does not check the ecosystem
  first. When two ecosystems share a name, the version keys have different shapes, Python can
  raise an error, and `POST /plans` answers 500, which scores that quarter 0. It depends on the
  order Python walks a set, so the same quarter can pass on one run and fail on the next.
  In our comparison of the two runs on GitHub's machines, the accepted stage 3 broke in 2 of 24
  plays, on 2 of 16 quarters, and stage 4 (`92fa269`, whose code the final revision only
  moves) in 4 of 24 plays, on 2 of 8 quarters. No quarter the band played met it, and none of
  the 32 in section 6.
- **Stage 4 at the largest stated data.** Importing the service's own export took 1.2 to 3.4 s on
  the verifier's best repeats (limit 10 s) and up to 12.8 s while other work filled the machine.
  A plan with 1,000 slots took 0.46 to 0.87 s at best (limit 1 s) and up to 3.4 s under that load.
- The verifier's timings come from one Windows machine with other work on it. Answers at the
  largest stated data are closer to the 1 s limit than typical ones; the verdict files give
  the numbers.
- Rulings where the specification is open (`ledger/`) could differ from a hidden check: body
  forms of `POST /tokens`, 404 for unknown routes, a case-insensitive `Bearer`, unknown query
  parameters ignored, and which refusals are stored for retries.
- We tested the mandates on this track only.
