# MEASURE round r1e-cand

Loss: lower is better. Score: supplied `quarter_score` against the starting policy's loss on the same seed (the measurement's own reference build). 'change' = target loss minus baseline loss, same seed.

## Profile default

| seed | start loss (ref build) | base loss | base score | base audit/det | cand loss | cand score | cand audit/det | change vs base |
|---|---|---|---|---|---|---|---|---|
| 850103691 | 91,431,352 | 91,431,352 | 0.0 | pass/same | 50,478,096 | 44.8 | pass/same | cand:-40,953,256 |
| 852049093 | 77,943,074 | 77,943,074 | 0.0 | pass/same | 39,768,177 | 49.0 | pass/same | cand:-38,174,897 |
| 174044349 | 79,616,585 | 79,616,585 | 0.0 | pass/same | 41,753,523 | 47.6 | pass/same | cand:-37,863,062 |
| 940841663 | 70,933,062 | 70,933,062 | 0.0 | pass/same | 35,545,609 | 49.9 | pass/same | cand:-35,387,453 |
| 931424305 | 70,669,576 | 70,669,576 | 0.0 | pass/same | 35,974,850 | 49.1 | pass/same | cand:-34,694,726 |
| 192565909 | 63,045,304 | 63,045,304 | 0.0 | pass/same | 32,837,779 | 47.9 | pass/same | cand:-30,207,525 |
| 519147748 | 56,451,333 | 56,451,333 | 0.0 | pass/same | 33,182,172 | 41.2 | pass/same | cand:-23,269,161 |
| 982654858 | 43,969,991 | 43,969,991 | 0.0 | pass/same | 24,352,999 | 44.6 | pass/same | cand:-19,616,992 |

## Response times (all requests, seconds; first play)

| target | profile | n | p50 | p95 | p99 | max | plan p99 | plan max | exposures max |
|---|---|---|---|---|---|---|---|---|---|
| base | default | 41602 | 0.0129 | 0.0152 | 0.019 | 0.0428 | 0.0268 | 0.0268 | 0.0098 |
| cand | default | 40560 | 0.0076 | 0.0272 | 0.0435 | 0.1062 | 0.0729 | 0.0729 | 0.0269 |

## Problems

- none
