# MEASURE round s3r1-b

Loss: lower is better. Score: supplied `quarter_score` against the starting policy's loss on the same seed (the measurement's own reference build). 'change' = target loss minus baseline loss, same seed.

## Profile standard

| seed | start loss (ref build) | base loss | base score | base audit/det | cand loss | cand score | cand audit/det | change vs base |
|---|---|---|---|---|---|---|---|---|
| 709605040 | 230,519,668 | 230,519,668 | 0.0 | pass/once | 142,185,210 | 38.3 | pass/once | cand:-88,334,458 |
| 896038306 | 229,665,542 | 229,665,542 | 0.0 | pass/once | 167,773,228 | 26.9 | pass/once | cand:-61,892,314 |
| 915521840 | 208,710,869 | 208,710,869 | 0.0 | pass/once | 157,500,690 | 24.5 | pass/once | cand:-51,210,179 |

## Profile shared

| seed | start loss (ref build) | base loss | base score | base audit/det | cand loss | cand score | cand audit/det | change vs base |
|---|---|---|---|---|---|---|---|---|
| 140357603 | 321,755,776 | 321,755,776 | 0.0 | pass/once | 227,963,511 | 29.2 | pass/once | cand:-93,792,265 |
| 658192620 | 375,956,979 | 375,956,979 | 0.0 | pass/once | 332,585,949 | 11.5 | pass/once | cand:-43,371,030 |
| 365979371 | 186,978,885 | 186,978,885 | 0.0 | pass/once | 167,793,435 | 10.3 | pass/once | cand:-19,185,450 |

## Profile staggered

| seed | start loss (ref build) | base loss | base score | base audit/det | cand loss | cand score | cand audit/det | change vs base |
|---|---|---|---|---|---|---|---|---|
| 8215307 | 263,106,933 | 263,106,933 | 0.0 | pass/once | 206,263,220 | 21.6 | pass/once | cand:-56,843,713 |
| 675072646 | 260,216,609 | 260,216,609 | 0.0 | pass/once | 214,289,189 | 17.6 | pass/once | cand:-45,927,420 |

## Response times (all requests, seconds; first play)

| target | profile | n | p50 | p95 | p99 | max | plan p99 | plan max | exposures max |
|---|---|---|---|---|---|---|---|---|---|
| base | standard | 27252 | 0.0058 | 0.0167 | 0.0308 | 0.1516 | 0.1516 | 0.1516 | 0.0629 |
| base | shared | 27753 | 0.0112 | 0.0228 | 0.0387 | 0.3432 | 0.2351 | 0.2351 | 0.0954 |
| base | staggered | 18913 | 0.0123 | 0.0192 | 0.0275 | 0.1164 | 0.0768 | 0.0768 | 0.0472 |
| cand | standard | 27274 | 0.0059 | 0.0183 | 0.0354 | 0.19 | 0.19 | 0.19 | 0.0631 |
| cand | shared | 27412 | 0.0119 | 0.0234 | 0.0419 | 0.3935 | 0.3808 | 0.3808 | 0.0306 |
| cand | staggered | 18753 | 0.0125 | 0.0194 | 0.0293 | 0.1421 | 0.1421 | 0.1421 | 0.0894 |

## Problems

- none
