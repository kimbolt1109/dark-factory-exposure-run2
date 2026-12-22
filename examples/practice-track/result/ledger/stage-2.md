# Stage 2 requirements ledger

Source: `challenges/toy/spec/stage-2.md` (rows U1 to U12) and the job message (rows K1 to K4).
The stage 1 rows L1 to L23 and rulings A1 to A7 (`ledger/stage-1.md`) also apply, to `stage-2/`.
"Checks" says whether the supplied checks (the isolated harness run, `test/stage_1` and `test/stage_2`) appear to cover the row.
Status: open, passed or blocked.

| Row | Source sentence | Checks | Status |
|---|---|---|---|
| U1 | "Keep the stage 1 API working." and "Stage 1 must still pass." (rows L1 to L23 on `stage-2/`) | yes (stage 1 suite) | passed |
| U2 | "The deliverable is unchanged: the service source, a `Dockerfile`, and a short `RUN.md` in one directory" | yes (build) | passed |
| U3 | "the command in `RUN.md` builds and starts the service with no manual steps." (ruling A1, run from `stage-2/`) | no | passed |
| U4 | "Add a page at `/` with these two elements" | yes | passed |
| U5 | `counter-value`: "Visible text containing only the current integer, e.g. `7`" (rulings B1, B2) | partly (small values only) | passed |
| U6 | `increment-button`: "A button that adds 1" | yes | passed |
| U7 | "On page load, read the value from `GET /counter`." | partly (the shown value only) | passed |
| U8 | "Clicking the button calls `POST /counter/increment` once and displays the returned value." (rulings B3, B4) | partly (not the call count, not a value changed by another client) | passed |
| U9 | "Reloading the page shows the server's current value, including increments made by another client." | yes | passed |
| U10 | "Any layout is fine." (ruling B5) | permission | passed |
| U11 | "Serve all assets from the container; no CDN is available at run time." (ruling B6) | partly (isolated mode) | passed |
| U12 | "Elements are located by the exact `data-testid` values above and by nothing else." (ruling B7) | yes | passed |
| K1 | Job: "Start from the accepted stage-1/: copy it forward to stage-2/ without its Git metadata and extend the copy" and keep it "in its own complete, buildable folder". | partly (build) | passed |
| K2 | Job: "Do not change stage-1/." (`stage-1/` identical to `50795a910ce6ef9f3189618e0c1ee8333a6fc7bb`) | no | passed |
| K3 | Job: "The repository is MIT licensed; use only dependencies whose licences allow that." | no | passed |
| K4 | Job repository check: only problems naming room.json, README.md or FACTORY.md are expected. | yes (`harness check`) | passed |

## Rulings

- **B1.** The element's text is the integer in plain decimal digits: no label, unit or digit grouping inside it (1000000, not 1,000,000). Labels may sit outside it.
- **B2.** The element never shows a number the server did not return. What it holds before the first read answers is undefined by the specification.
- **B3.** "Displays the returned value" means the value in that response, not the old display plus 1. If another client increments between load and click, the page shows the server's new number.
- **B4.** Each click on the enabled button sends exactly one `POST`. After several quick clicks have all been answered, the page shows the server's latest value, not an earlier answer that arrived late.
- **B5.** The specification names three states: loaded, after a click, after a reload. Each must be readable, with both elements visible and no sideways scrolling, at phone and desktop widths.
- **B6.** The page loads nothing from another origin. A missing favicon is not a problem.
- **B7.** Each `data-testid` value is on exactly one element.
- **B8.** How the page behaves when a request fails is undefined by the specification and is no ground to BLOCK, provided B2 holds.
