# MEASURE round s2r1-cand

Loss: lower is better. Score: supplied `quarter_score` against the starting policy's loss on the same seed (the measurement's own reference build). 'change' = target loss minus baseline loss, same seed.

## Profile default

| seed | start loss (ref build) | base loss | base score | base audit/det | cand loss | cand score | cand audit/det | change vs base |
|---|---|---|---|---|---|---|---|---|
| 860266153 | 72,961,831 | 72,961,831 | 0.0 | pass/same | 25,354,891 | 65.2 | pass/same | cand:-47,606,940 |
| 768549902 | 65,750,151 | 65,750,151 | 0.0 | pass/same | 33,288,266 | 49.4 | pass/same | cand:-32,461,885 |
| 253206282 | 49,848,142 | 49,848,142 | 0.0 | pass/same | 21,722,260 | 56.4 | pass/same | cand:-28,125,882 |
| 328249366 | 50,212,933 | 50,212,933 | 0.0 | pass/same | 24,945,629 | 50.3 | pass/same | cand:-25,267,304 |
| 548931089 | 45,525,518 | 45,525,518 | 0.0 | pass/same | 25,577,868 | 43.8 | pass/same | cand:-19,947,650 |
| 167242808 | 43,109,442 | 43,109,442 | 0.0 | pass/same | 27,894,984 | 35.3 | pass/same | cand:-15,214,458 |
| 707022604 | 60,525,007 | 60,525,007 | 0.0 | pass/same | 46,238,196 | 23.6 | pass/same | cand:-14,286,811 |
| 316477196 | 47,630,018 | 47,630,018 | 0.0 | pass/same | 35,108,407 | 26.3 | pass/same | cand:-12,521,611 |

## Response times (all requests, seconds; first play)

| target | profile | n | p50 | p95 | p99 | max | plan p99 | plan max | exposures max |
|---|---|---|---|---|---|---|---|---|---|
| base | default | 43494 | 0.0217 | 0.048 | 0.068 | 0.2449 | 0.1465 | 0.1465 | 0.0454 |
| cand | default | 44410 | 0.0134 | 0.0315 | 0.0585 | 0.1187 | 0.0709 | 0.0709 | 0.0197 |

## Problems

- none
