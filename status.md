# Factory status (lead)

Clock times are local (KST) from the build machine.

## Stage 1
- Opened: 02:29
- Handoffs sent: 02:32 (HANDOFF 1-4/4 to builder, verifier, metrics; all ACKed by 02:34)
- First revision: 761cfe0 at 02:41 -> verifier BLOCK at ~02:50 (row 12: GET /_test/export 0.47-0.60 s at 180k exposures)
- Fix cycle 1: opened 02:58, builder REVISION 0a2f35b at ~03:01
- First PASS: 03:04 (verifier VERDICT PASS 0a2f35b2817816f7d8f58e1522a7d88bfcc63415, commit ee59926)
- BLOCK count: 1
- Accepted revision (service as built): 0a2f35b2817816f7d8f58e1522a7d88bfcc63415, accepted 03:04
- Objective round 1 (45 min box): opened 03:04, closes 45 minutes later (see below)
- Objective round 1 timeline: baseline MEASURE (metrics, 8 seeds, reference = starting policy, all equal) received 03:20 (due 03:14; two metrics pipeline attempts failed first). Proposal B (net_new) picked 03:22. Deadlines: builder REVISION 03:32, verifier VERDICT 03:41, metrics MEASURE 03:48, decision 03:49. Default stays reference unless adopted; if not adopted the folder is reverted.
