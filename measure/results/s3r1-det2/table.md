# MEASURE round s3r1-det2

Loss: lower is better. Score: supplied `quarter_score` against the starting policy's loss on the same seed (the measurement's own reference build). 'change' = target loss minus baseline loss, same seed.

## Profile standard

| seed | start loss (ref build) | cand loss | cand score | cand audit/det | change vs cand |
|---|---|---|---|---|---|
| 896038306 | 167,773,228 | 167,773,228 | 0.0 | pass/same | 0 |

## Profile shared

| seed | start loss (ref build) | cand loss | cand score | cand audit/det | change vs cand |
|---|---|---|---|---|---|
| 140357603 | 227,963,511 | 227,963,511 | 0.0 | pass/same | 0 |

## Profile staggered

| seed | start loss (ref build) | cand loss | cand score | cand audit/det | change vs cand |
|---|---|---|---|---|---|
| 675072646 | 214,289,189 | 214,289,189 | 0.0 | pass/same | 0 |

## Response times (all requests, seconds; first play)

| target | profile | n | p50 | p95 | p99 | max | plan p99 | plan max | exposures max |
|---|---|---|---|---|---|---|---|---|---|
| cand | standard | 9295 | 0.0055 | 0.0111 | 0.0349 | 0.1827 | 0.1827 | 0.1827 | 0.0386 |
| cand | shared | 9088 | 0.0055 | 0.0108 | 0.0303 | 0.285 | 0.285 | 0.285 | 0.0228 |
| cand | staggered | 9443 | 0.0056 | 0.0114 | 0.0323 | 0.1574 | 0.1574 | 0.1574 | 0.071 |

## Problems

- none
