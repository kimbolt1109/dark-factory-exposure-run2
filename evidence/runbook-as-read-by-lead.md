# Dark Factory submitted run: runbook (for whoever continues)

State at 04:10 KST Sun 20 Dec: Band room 32de2f00 (the newest "New Session" room) holds the
submitted run. Stage 1 accepted (lead commit b843d1d, accepted revision 0f9c13d); the human-side
isolated check claims stage 1. Seats: lead, builder, verifier, metrics, all Claude Code, Sonnet 5.5.

## Rules that must not be broken
- In that room, the human sends only the stage dispatches, nothing else: no nudges, no questions.
- Send stage N only after lead's commit says stage N-1 is accepted and its objective work is done.
- Never commit under `stage-N/`. Never amend, rebase or squash the seats' history.
- Keep open: Band Desktop, the daemon PowerShell window (`start-clean-daemon.ps1`, started through
  WMI), and the Ubuntu keep-alive console (`wsl -d Ubuntu-24.04 -u root -e sleep infinity`).
  If they die, restart them through WMI (`Invoke-CimMethod Win32_Process Create`), never as a
  child of an agent session.

## Sending stage N (2, 3, 4)
1. Check the weekly usage meter has room (Claude Code status line `wk:`).
2. `Set-Clipboard (Get-Content -Raw C:\bw\dispatch-sN.txt).TrimEnd()` and compare with Get-Clipboard.
3. Band Desktop > Rooms > the newest "New Session" room (the one with 4 seats and commits
   since 02:25). In the composer type `@lea`, pick `lead kimbolt1109/lead` so it becomes a chip,
   then Ctrl+V, check the text starts "You are the lead seat ... Build stage N", send.
4. Watch: `bash watch_stage.sh N` (scratchpad) or `git -C C:\bw\result log`. lead's accept commit
   reads like "Lead: stage N accepted at <rev>" or "... objective round kept, accepted <rev>".

## After the last stage
1. Interrupt nothing until lead's final report; then confirm all seats idle.
2. Room: room's menu > Open in Band > console > menu > Download > Download full session; save
   unchanged as `C:\bw\result\room.json`. Read it for credentials before committing.
3. `C:\bw\tools\usage.cmd` with `--exclude <id>` for each line of
   `C:\bw\runs\practice-1\excluded-sessions.txt` -> `C:\bw\result\usage.json`.
4. README.md and FACTORY.md from `C:\bw\kit\submission\` skeletons with measured values; Claude-only
   seats (all Sonnet 5.5); disclose: practice room rehearsal, daemon restart, Docker integration
   repair by the seats, repo-local git identity set at 02:28 KST, first commit 07c436f authored with
   the human's global identity.
5. `harness.cmd check /mnt/c/bw/result --track exposure`; fresh clone; `harness run --all --mode isolated`.
6. Public GitHub push needs the user's yes (and their decision on commit 07c436f's email).
   Submit repo URL + PDF deck + video (<= 5 min) before Tue 22 Dec 02:00 KST.

## Log of human-side environment actions (disclose in FACTORY.md)
- 02:28 KST: repo-local git identity `factory seat <seat@factory.local>` in C:\bw\result.
- 04:05 KST: human-side isolated check of stage 1: claimed stage 1.
- 05:46 KST: human-side isolated check of stage 2 failed before any test: docker build could not
  load python:3.12-slim metadata ("error getting credentials", Docker Desktop credential helper
  `credsStore: desktop.exe` in WSL root's ~/.docker/config.json). Backed up to
  config.json.bak-20261220 and set to `{}` (public images need no credentials). Re-run: claimed stage 2.
  The seats' own checks had used host mode (the stage 1-2 dispatches named no mode).
- 05:52 KST: stage 3 dispatched; stage 3 and 4 dispatches name `--mode isolated` in the stage check.
- 07:13 KST (band, not human): stage-3 incident recorded by lead in status.md: the verifier's grep of the spec folder printed two lines of stage-4.md (import floor sentence); disclosed by the verifier, nothing else opened. FACTORY.md "what failed": search specs only inside the current stage file.
- 11:20 KST: stage 3 final (accepted 18a0fcc after 2 BLOCKs; objective round 1 measured and rolled back, b18f201 = revert, verifier PASS).
- 11:43-11:46 KST: Docker WSL integration lost again (socket gone in Ubuntu); human ran `docker desktop restart` twice; reset root ~/.docker/config.json to {} after each (restart rewrites credsStore). Human-side isolated check of stage 3: claimed stage 3 (stage 4 suite fails, no overshoot).
- 11:47 KST: stage 4 dispatched (final stage; lead posts the final report for all four stages, then the band stops). Next: packaging per "After the last stage".
- ~13:20 KST: Ubuntu distro stopped (Ubuntu keep-alive had died with the 11:46 Docker restart and was not relaunched); verifier's stage-4 driver run4.sh (out/f502d04-d) died mid "container" step; verifier kept polling run.log for "== done". No seat restarted WSL/Docker (checked transcripts).
- 13:49 KST: human relaunched the keep-alive via WMI (pid 13060), ran `docker desktop restart`, reset root ~/.docker/config.json to {}, hello-world OK in Ubuntu. No message to the room. LESSON: after every Docker Desktop restart, relaunch the Ubuntu keep-alive.
- ~14:06 KST: Ubuntu distro stopped again (keep-alive died with it) seconds after verifier's driver started the "s4limits" step (run f502d04-h); its "container" (13:54, f502d04-e) and "s4container" (14:05, f502d04-g) reruns had passed. Docker logs and kernel log show no cause (no OOM lines; dmesg flooded by dxg messages). Unconfirmed hypothesis: WSL VM memory pressure from max-size limits probes (VM has 7.8 GB; container capped at 3 GB, probe side uncapped).
- 14:24 KST: human repair #3: `docker desktop restart`, keep-alive relaunched via WMI after the restart (pid 4232), credsStore cleared, hello-world OK. No message to the room.
- 14:24:29 KST: Ubuntu distro crashed again ~1 min after repair #3, with NO verifier test running (so the limits-probe hypothesis is wrong). Docker backend log: "docker-desktop-user-distro proxy has exited", then every wsl.exe call into Ubuntu returned Wsl/Service/E_UNEXPECTED ("pipe is being closed"). No Windows System/Application events; WSL 2.6.3; Ubuntu runs systemd; default WSL distro is docker-desktop; Docker's IntegratedWslDistros setting logged as empty after restarts. Root cause unknown (deep-dive candidate). Stopped restarting Docker: each restart also kills containers a seat may be using. The band repaired Docker itself in stage 3 (Windows docker.exe shim).
- ~14:41 KST: Ubuntu stopped a 4th time (verifier run f502d04-j died in s3limits after s2limits PASS; R06M FAIL logged under load).
- 15:00-15:22 KST (user allowed "reset WSL and restart Docker"): `wsl --shutdown`; `docker desktop restart` hung (frontend left half-stopped) -> stopped those Docker processes, `wsl --terminate docker-desktop`, relaunched Docker Desktop via WMI. Docker worked from Windows but NOT inside Ubuntu: Docker's settings-store.json had no IntegratedWslDistros (backend log at 14:23:09 showed the list being set to nil) and the default WSL distro is docker-desktop, so Ubuntu had no integration agent. Backed up settings-store.json (.bak-20261220-1520), restored "IntegratedWslDistros": ["Ubuntu-24.04"], relaunched Docker: docker OK in Ubuntu after 10 s, pull + hello-world OK, setting kept, keep-alive running, credsStore cleared.
  Possible root cause of the Ubuntu crashes (unconfirmed): Docker losing the Ubuntu integration entry and tearing the agent down. Watch whether crashes stop now.
- 17:50 KST: user approved the public GitHub push; the 07c436f email choice is still pending, so no push until it arrives.
- 23:13 KST: band stopped (stage 4 accepted 179e936). Human-side isolated check of the repo: claimed stage 4 (stages 1-4 pass).
- 23:20-23:50 KST: usage.json (4 sessions, sonnet only, practice excluded), README.md, FACTORY.md, dispatch/, tools/ committed as 3340ab4 (noreply identity). harness check: only room.json missing. Fresh-clone --all isolated run started.
- REMAINING: (1) room.json: Band Desktop, room's ⋮ menu > Open in Band > ⋮ > Download > Download full session, save unchanged as C:\bw\result\room.json, commit; re-run harness check. (2) fresh-clone result. (3) PDF deck + video (<= 5 min). (4) push after the 07c436f email choice (push itself approved). (5) user submits the form before Tue 22 Dec 02:00 KST.
- 23:40 KST: fresh clone of 3340ab4, `--all --mode isolated`: stages 1-4 pass, highest contiguous 4, claimed stage 4 (C:\bw\runs\fresh-clone-check2). Remaining: room.json, deck, video, push after the 07c436f choice.
- 01:17-01:22 KST Tue 22 Dec: room.json (Band Desktop > room menu > Transcript > Download > Full transcript; room 32de2f00, 4,956 messages, unchanged) committed 2c06fa6 and pushed; repo public at https://github.com/kimbolt1109/dark-factory-exposure (history pushed unchanged, incl. 07c436f). harness check: ok (gates 1, 2, mandate part of 4). Video https://youtu.be/j9Ngmnd7TDs (unlisted, 3:03, recording of the room). Deck C:\bw\submission\deck.pdf (10 pages). SUBMITTED on Starfield 01:21 KST; editable until close, which the form states as Dec 22 18:00 GMT+1 = Wed 23 Dec 02:00 KST. Confirmation: C:\bw\submission\submitted-confirmation.png.
- 01:30-02:05 KST Tue 22 Dec, improvement round 1: FACTORY.md room.json line fixed (f942fe2); stand-up recipe + daemon launcher + seat settings in tools/ + corrected seat commit count 101 (754875f); README links video v2 (3a5e4c6). Fresh clone of 754875f from GitHub, harness --all --mode isolated: all four folders claim their stage (C:\bw\checks\final-clone). Video v2 https://youtu.be/Hw-GiiCugAw (4:01, unlisted; v1 j9Ngmnd7TDs left unlisted, unused). Deck v2 12 pages (teamwork + app slides). Form: video link, PDF, cover image, summary (101 seat commits) updated; still Submitted.
- 02:05-02:40 KST Tue 22 Dec, improvement round 2 (independent GPT + Claude review vs the rubric, each finding verified against the band's files): docs 6c42f0a/b432ffb (7a5ced6 BLOCK vs the verifier's half-limit bar, spec 1 s; human-action framing; 07c436f identity note; first-BLOCK times 37 min / 46 min / 3 h 38 m; RL27 latency exception behind metrics' REJECT labels; accepted stage-3 17.4 s import overrun; stage-1 range -50.2% to -63.5%; host layout for wrappers). Video v3 https://youtu.be/Pd7HSvUkBKo (caption fixed; v1 and v2 left unlisted, unused). README ab46a7c links v3. Form: video v3, deck round 2 PDF.
