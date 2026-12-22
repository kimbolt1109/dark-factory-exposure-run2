# Factory status (lead)

Clock times are local (KST) on the build machine, Tue 22 Dec 2026.

## Stage 1 (final)
- Opened: 02:29. Handoffs sent: 02:32; all seats ACKed by ~02:34.
- Revision 761cfe0 (builder, 02:41) -> verifier BLOCK ~02:50 (row 12: GET /_test/export 0.47-0.60 s at 180k exposures, bar 0.5 s).
- Fix cycle 1: opened 02:58 -> builder REVISION 0a2f35b (~03:01) -> verifier PASS at 03:04 (first PASS; commit ee59926). Accepted 03:04.
- BLOCK count: 1. Verdicts: 1 BLOCK, 3 PASS (0a2f35b, b060d1e candidate, 4661317).
- Objective round 1 (45 min box 03:04-03:49): opened 03:04. Baseline MEASURE (reference = starting policy, 8 fresh seeds) arrived 03:20 (due 03:14; two metrics pipeline attempts failed first). Proposal B (net_new) picked 03:22; builder REVISION b060d1e 03:26; verifier PASS b060d1e ~03:39; metrics MEASURE 03:44: better on 8 of 8 seeds (loss -19.6M to -41.0M, scores 41.2-49.9, mean 46.8), audits clean on 16 plays, deterministic, max response 106 ms. Decision 03:45: adopt. Builder flipped the default (REVISION 4661317, 03:45); verifier PASS 4661317 at 03:48. Outcome: KEPT.
- Accepted revision (final): 4661317af6d3691b1a7a1d5c320ea77638094ba7 (verdict commit 8d9ae3d), accepted 03:49.
- Time per stage: build + first PASS 35 min (02:29-03:04); objective round 45 min (03:04-03:49); stage 1 total 80 min.
- Open risks: (1) at the adversarial maximum (all 300 deployments on the same 30 packages, 600 advisories x 10 ranges, 180k open exposures) export and 1000-slot plans exceeded 0.5 s (up to 0.98 s, limit 1 s) in verifier runs under host load, on both 0a2f35b-era code and the candidate; quiet-machine runs were 0.04-0.3 s. net_new answers in 0.04-0.11 s there, so the plan risk shrank; export is the remaining one. (2) net_new measured at the default size (200 deployments) only; on larger worlds it falls back to the reference past its operation budget (500,000 units / 250,000 exposures). (3) Rulings the spec left open (ledger): POST /tokens body forms, 404 vs 405 for unknown routes, auth scheme case-insensitive, unknown query parameters ignored, which responses are recorded for retries. A hidden suite that reads these differently would fail those rows.
- Process notes: the lead sent one stray junk message by mistake at ~02:31 (no seat was affected); the lead's first fix-cycle message said 02:55, the real clock was 02:58; the default flip was verified inside the box (03:48).

## Stage 2
- Opened: 03:51 (job message). Ledger written 03:52; handoffs sent 03:53; all seats ACKed by ~04:00.
- First revision c37b61b at 04:12 -> verifier BLOCK at 05:28 (typical-profile export 0.55 s vs stage 1 0.2 s; POST /freezes malformed deployment_id 404 instead of 422). Fix cycle 1 opened 05:28.
- Fix revision c8926d2abe69dd50990e4816c7f24c3bbd0b1248 (builder, ~05:55) -> verifier PASS at 06:44 (commit 32cdfc2). First PASS 06:44. (The builder's message gave a wrong full hash; lead corrected it 05:57.)
- BLOCK count: 1. Verdicts so far: 1 BLOCK, 1 PASS.
- Accepted revision (service as built): c8926d2abe69dd50990e4816c7f24c3bbd0b1248, accepted 06:45. Build time to first PASS 173 min (03:51-06:44); the verifier's two full runs took about 70 and 45 min.
- Objective round (45 min box): opens 06:45, closed 07:24 (decision before the 07:30 box end).
- Round 1 timeline: PICK port (06:46); builder candidate 80e3225 delivered 06:49 (default = ported net_new, PLANNER_STRATEGY=reference selects the reference); verifier focused run started ~06:50; metrics MEASURE received ~07:06 (commit 9ffa70f): candidate better on 8 of 8 seeds (scores 23.6-65.2, mean 43.8), audits clean on 32 plays, deterministic, max response 119 ms. Waiting for the verifier's verdict on 80e3225 (due 07:22); decision 07:30.
- Round 1 outcome (07:24): KEPT. Verifier PASS 80e3225056cf62ac5f108aafc8e2f08e6b8a7ace (commit 552de59; supplied check passes, repository check only the 3 expected problems, contamination clean, reference selectable with PLANNER_STRATEGY=reference and its probes pass, stage-1/ identical to 4661317). Metrics: better on 8 of 8 seeds, audits clean. Timing disclosure: one first plan at the typical profile 0.510 s on a quiet repeat (host load 21%), the other repeats 0.417 s and 0.214 s even at 96-100% load; not persistent, under the spec's 1 s limit; loaded repeats up to plan 1.32 s / export 0.70 s are disclosures (no paired reference run).
- Stage 2 final: BLOCK count 1; verdicts 1 BLOCK, 2 PASS (c8926d2, 80e3225); rounds kept 1, rolled back 0. Accepted revision: 80e3225056cf62ac5f108aafc8e2f08e6b8a7ace (fallback revision c8926d2abe69dd50990e4816c7f24c3bbd0b1248). Accepted 07:24.

## Stage 3
- Opened: 07:40 (job message at about 07:37). Spec read and ledger `ledger/stage-3.md` (S3-0..S3-26, rulings R-DEFAULT3, R-ORDER3, R-HIST, R-FOLDER3) written before the handoffs. Objective work: up to 2 rounds of 60 minutes after the PASS; write turn for metrics if the kept strategy's mean score stays under 60 with >= 30 minutes of objective time left.
- Handoffs 07:41; ACKs metrics 07:50, verifier 07:52, builder 08:03 (lead asked once 08:01). First revision 8b02576a7c7c32d394c378d562cfd8f69496a3c2 delivered 08:31 (builder's supplied stage check b3-run1 08:26-08:29: stages 1-3 pass). Passed to the verifier 08:32. Builder disclosure: planner operation bound can cut a plan at the adversarial profile.
- BLOCK 1 (stage 3): verifier VERDICT BLOCK 8b02576a7c7c32d394c378d562cfd8f69496a3c2 at 11:01 (run 08:32-11:01). Problems: (1) S3-25 test and helper names/data shared with the supplied sample/world; (2) S3-24 quiet-machine misses: stage-2 data regression (plain adversarial plan 0.42-0.84 s vs 0.10-0.34, export, import) and stage-3 adversarial plan 0.67-0.86 s. Lead rulings: (a) regression and (b) plan over 0.5 s are BLOCK items (mandate: over half the limit at the stated maximum); concurrent-read stall is a disclosure. Fix cycle 1 opened 11:02.
- Fix cycle 1 revision d6b5310e263db43ef2d46caf01a61a6966c017cb delivered 11:33 (builder's supplied check b3-run2 11:27-11:32: stages 1-3 pass); passed to the verifier 11:34.
