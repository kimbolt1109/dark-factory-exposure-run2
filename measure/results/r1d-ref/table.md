# MEASURE round r1d-ref

Loss: lower is better. Score: supplied `quarter_score` against the starting policy's loss on the same seed (the measurement's own reference build). 'change' = target loss minus baseline loss, same seed.

## Profile default

| seed | start loss (ref build) | base loss | base score | base audit/det | change vs base |
|---|---|---|---|---|---|
| 174044349 | 79,616,585 | 79,616,585 | 0.0 | pass/same | 0 |
| 192565909 | 63,045,304 | 63,045,304 | 0.0 | pass/same | 0 |
| 519147748 | 56,451,333 | 56,451,333 | 0.0 | pass/same | 0 |
| 850103691 | 91,431,352 | 91,431,352 | 0.0 | pass/same | 0 |
| 852049093 | 77,943,074 | 77,943,074 | 0.0 | pass/same | 0 |
| 931424305 | 70,669,576 | 70,669,576 | 0.0 | pass/same | 0 |
| 940841663 | 70,933,062 | 70,933,062 | 0.0 | pass/same | 0 |
| 982654858 | 43,969,991 | 43,969,991 | 0.0 | pass/same | 0 |

## Response times (all requests, seconds; first play)

| target | profile | n | p50 | p95 | p99 | max | plan p99 | plan max | exposures max |
|---|---|---|---|---|---|---|---|---|---|
| base | default | 41602 | 0.0129 | 0.0152 | 0.019 | 0.0428 | 0.0268 | 0.0268 | 0.0098 |

## Problems

- none
