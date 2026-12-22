# Stage 2 probe list (verifier)

Written from the specification sentences in `ledger/stage-2.md`, before any stage 2 code was seen.
One probe per ledger row. Host side in `probes.py`, browser side in `ui.py`.

Run, in Linux, against a fresh clone:

    python3 verify/stage-2/probes.py --clone <fresh clone> --rev <revision> --out <new folder>

The service runs with `--cpus 2 --memory 3g` on a Docker `--internal` network (no outbound network).
The browser (Chromium, from the `df-harness-runner` image) runs in a second container on that network.
Phone widths: 320 and 390. Desktop width: 1280. A time problem is any answer over 2.5 s.

| Row | Probe | Pass when |
|---|---|---|
| U1 | The stage 1 probes (`verify/stage-1/probes.py --stage stage-2`). | All pass. |
| U2 | List `stage-2/` (row L1 of the stage 1 probes). | `Dockerfile`, short `RUN.md` and source. |
| U3 | The one command line in `stage-2/RUN.md` (row L2 of the stage 1 probes). | Healthy on host port 8080 with no manual step. |
| U4 | `GET /`, open it in the browser; then 100 clients at once fetch `/` and every asset the page loaded. | HTML page with both elements visible; every answer within 2.5 s. |
| U5 | Seed 0, 7, 999999, 1000000 and load each; click from 1000000 (B1). Watch every text the element ever holds (B2). | Visible text is exactly the decimal integer, no generated label; never a number the server did not return. |
| U6 | Check the element is a button; click it with the mouse, then Enter, then Space. | Each adds exactly 1 on the server. |
| U7 | Count requests during load. Then answer `GET /counter` with 4242 in the browser. | Load reads `GET /counter`, sends no POST, and shows what that answer says. |
| U8 | One click; another client adds 5 before the click; POST answered with 5000 in the browser (B3); 10 fast clicks with slow answers; first answer arriving after the second; click while the first read is still unanswered (B4); POST failing (B2, B8). | One POST per click on the enabled button; shows the returned value; after all answers, shows the server's latest value. |
| U9 | Load; another client adds 3; reload. Seed a lower value; reload. | Reload shows the server's value both times. |
| U10 | Screenshots of loaded, after click, after reload at 320, 390 and 1280; also with 1000000 to 1000001 (B5). | Both elements inside the window and not overlapping, text at least 12 px, no sideways scroll. |
| U11 | Record every request and response; scan the served files for outside addresses (B6). | All from the service's own origin; nothing failed but a favicon; no page errors. |
| U12 | Count each `data-testid` in all three states (B7). | Exactly one element each. |
| K1 | Look in `stage-2/` for Git metadata; compare its files with accepted `stage-1/`; build it alone. | No `.git`; extends the stage 1 files; builds. |
| K2 | `git diff` of `stage-1/` between `50795a9` and the revision. | No difference. |
| K3 | Read `LICENSE`, the base images, declared dependencies and any bundled asset. | MIT repository; every licence allows the use. Judged by hand. |
| K4 | `harness check` on the fresh clone. | Only problems naming `room.json`, `README.md` or `FACTORY.md`. |

Also done for every revision, outside the row probes: the supplied stage check in isolated mode,
screenshots read against the builder's design note, and a search of `stage-2/` for names, constants
or data that appear only in the supplied test materials.
