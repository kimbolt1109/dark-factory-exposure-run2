# MEASURE round r1b-ref

Loss: lower is better. Score: supplied `quarter_score` against the starting policy's loss on the same seed (the measurement's own reference build). 'change' = target loss minus baseline loss, same seed.

## Profile default

| seed | start loss (ref build) | base loss | base score | base audit/det | change vs base |
|---|---|---|---|---|---|
| 253038118 | 56,962,088 | blocked | 0.0 | blocked | None |
| 257824895 | 66,831,454 | blocked | 0.0 | blocked | None |
| 516847673 | 64,211,983 | blocked | 0.0 | blocked | None |
| 60544258 | 71,152,482 | blocked | 0.0 | blocked | None |
| 652090015 | 47,357,512 | blocked | 0.0 | blocked | None |
| 891125126 | 63,610,769 | blocked | 0.0 | blocked | None |
| 911937784 | 60,142,499 | blocked | 0.0 | blocked | None |
| 974933319 | 67,346,389 | blocked | 0.0 | blocked | None |

## Response times (all requests, seconds; first play)

| target | profile | n | p50 | p95 | p99 | max | plan p99 | plan max | exposures max |
|---|---|---|---|---|---|---|---|---|---|

## Problems

- base default 891125126: no healthy response in 60 s
- base default 974933319: no healthy response in 60 s
- base default 652090015: no healthy response in 60 s
- base default 60544258: no healthy response in 60 s
- base default 911937784: no healthy response in 60 s
- base default 257824895: no healthy response in 60 s
- base default 253038118: no healthy response in 60 s
- base default 516847673: no healthy response in 60 s
