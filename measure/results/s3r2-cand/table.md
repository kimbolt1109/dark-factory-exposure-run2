# MEASURE round s3r2-cand

Loss: lower is better. Score: supplied `quarter_score` against the starting policy's loss on the same seed (the measurement's own reference build). 'change' = target loss minus baseline loss, same seed.

## Profile standard

| seed | start loss (ref build) | net loss | net score | net audit/det | cand loss | cand score | cand audit/det | change vs net |
|---|---|---|---|---|---|---|---|---|
| 709605040 | 230,519,668 | 142,185,210 | 38.3 | pass/once | 142,185,210 | 38.3 | pass/once | cand:+0 |
| 896038306 | 229,665,542 | 167,773,228 | 26.9 | pass/once | 167,773,228 | 26.9 | pass/once | cand:+0 |
| 915521840 | 208,710,869 | 157,500,690 | 24.5 | pass/once | 157,500,690 | 24.5 | pass/once | cand:+0 |

## Profile shared

| seed | start loss (ref build) | net loss | net score | net audit/det | cand loss | cand score | cand audit/det | change vs net |
|---|---|---|---|---|---|---|---|---|
| 658192620 | 375,956,979 | 332,585,949 | 11.5 | pass/once | 332,585,949 | 11.5 | pass/once | cand:+0 |
| 140357603 | 321,755,776 | 227,963,511 | 29.2 | pass/once | 228,235,849 | 29.1 | pass/once | cand:+272,338 |
| 365979371 | 186,978,885 | 167,793,435 | 10.3 | pass/once | 168,171,866 | 10.1 | pass/once | cand:+378,431 |

## Profile staggered

| seed | start loss (ref build) | net loss | net score | net audit/det | cand loss | cand score | cand audit/det | change vs net |
|---|---|---|---|---|---|---|---|---|
| 675072646 | 260,216,609 | 214,289,189 | 17.6 | pass/once | 214,289,189 | 17.6 | pass/once | cand:+0 |
| 8215307 | 263,106,933 | 206,263,220 | 21.6 | pass/once | 206,263,220 | 21.6 | pass/once | cand:+0 |

## Response times (all requests, seconds; first play)

| target | profile | n | p50 | p95 | p99 | max | plan p99 | plan max | exposures max |
|---|---|---|---|---|---|---|---|---|---|
| net | standard | 27274 | 0.0176 | 0.0306 | 0.0525 | 0.1849 | 0.1835 | 0.1835 | 0.1045 |
| net | shared | 27412 | 0.0175 | 0.037 | 0.0587 | 0.5458 | 0.5458 | 0.5458 | 0.0844 |
| net | staggered | 18753 | 0.0172 | 0.0375 | 0.0597 | 0.179 | 0.1338 | 0.1338 | 0.179 |
| cand | standard | 27274 | 0.0126 | 0.0296 | 0.0676 | 0.5076 | 0.5076 | 0.5076 | 0.0708 |
| cand | shared | 27399 | 0.0124 | 0.0297 | 0.0642 | 0.4027 | 0.4027 | 0.4027 | 0.0584 |
| cand | staggered | 18753 | 0.0065 | 0.0247 | 0.0592 | 0.5772 | 0.5772 | 0.5772 | 0.0747 |

## Problems

- cand shared 140357603: worse than net by 272,338
- cand shared 365979371: worse than net by 378,431
- net shared: a response took 0.5458 s (bar 0.5 s; a risk if baseline shows it too)
- cand standard: a response took 0.5076 s (bar 0.5 s; a risk if baseline shows it too)
- cand staggered: a response took 0.5772 s (bar 0.5 s; a risk if baseline shows it too)
