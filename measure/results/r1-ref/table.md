# MEASURE round r1-ref

Loss: lower is better. Score: supplied `quarter_score` against the starting policy's loss on the same seed (the measurement's own reference build). 'change' = target loss minus baseline loss, same seed.

## Profile default

| seed | start loss (ref build) | base loss | base score | base audit/det | change vs base |
|---|---|---|---|---|---|
| 216338518 | 54,672,563 | blocked | 0.0 | blocked | None |
| 248117119 | 83,069,501 | blocked | 0.0 | blocked | None |
| 353167383 | 65,625,181 | blocked | 0.0 | blocked | None |
| 440116725 | 62,714,724 | blocked | 0.0 | blocked | None |
| 467351061 | 65,135,344 | blocked | 0.0 | blocked | None |
| 487570564 | 60,270,135 | blocked | 0.0 | blocked | None |
| 55669329 | 61,115,138 | blocked | 0.0 | blocked | None |
| 821464003 | 84,023,127 | blocked | 0.0 | blocked | None |

## Response times (all requests, seconds; first play)

| target | profile | n | p50 | p95 | p99 | max | plan p99 | plan max | exposures max |
|---|---|---|---|---|---|---|---|---|---|

## Problems

- base default 440116725: no healthy response in 60 s
- base default 216338518: no healthy response in 60 s
- base default 467351061: no healthy response in 60 s
- base default 821464003: no healthy response in 60 s
- base default 353167383: no healthy response in 60 s
- base default 487570564: no healthy response in 60 s
- base default 248117119: no healthy response in 60 s
- base default 55669329: no healthy response in 60 s
