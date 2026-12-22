# MEASURE round s3r3-g2

Loss: lower is better. Score: supplied `quarter_score` against the starting policy's loss on the same seed (the measurement's own reference build). 'change' = target loss minus baseline loss, same seed.

## Profile standard

| seed | start loss (ref build) | net loss | net score | net audit/det | g50 loss | g50 score | g50 audit/det | g75 loss | g75 score | g75 audit/det | change vs net |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 896038306 | 229,665,542 | 167,773,228 | 26.9 | pass/once | 161,224,022 | 29.8 | pass/once | 156,927,837 | 31.7 | pass/once | g50:-6,549,206, g75:-10,845,391 |
| 915521840 | 208,710,869 | 157,500,690 | 24.5 | pass/once | 152,307,998 | 27.0 | pass/once | 152,661,399 | 26.9 | pass/once | g50:-5,192,692, g75:-4,839,291 |
| 709605040 | 230,519,668 | 142,185,210 | 38.3 | pass/once | 144,376,107 | 37.4 | pass/once | 146,820,330 | 36.3 | pass/once | g50:+2,190,897, g75:+4,635,120 |

## Profile shared

| seed | start loss (ref build) | net loss | net score | net audit/det | g50 loss | g50 score | g50 audit/det | g75 loss | g75 score | g75 audit/det | change vs net |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 140357603 | 321,755,776 | 227,963,511 | 29.2 | pass/once | 202,440,252 | 37.1 | pass/once | 203,195,648 | 36.8 | pass/once | g50:-25,523,259, g75:-24,767,863 |
| 365979371 | 186,978,885 | 167,793,435 | 10.3 | pass/once | 157,488,307 | 15.8 | pass/once | 157,754,977 | 15.6 | pass/once | g50:-10,305,128, g75:-10,038,458 |
| 658192620 | 375,956,979 | 332,585,949 | 11.5 | pass/once | 326,322,089 | 13.2 | pass/once | 326,389,971 | 13.2 | pass/once | g50:-6,263,860, g75:-6,195,978 |

## Profile staggered

| seed | start loss (ref build) | net loss | net score | net audit/det | g50 loss | g50 score | g50 audit/det | g75 loss | g75 score | g75 audit/det | change vs net |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 8215307 | 263,106,933 | 206,263,220 | 21.6 | pass/once | 199,671,737 | 24.1 | pass/once | 206,070,486 | 21.7 | pass/once | g50:-6,591,483, g75:-192,734 |
| 675072646 | 260,216,609 | 214,289,189 | 17.6 | pass/once | 213,041,534 | 18.1 | pass/once | 212,151,445 | 18.5 | pass/once | g50:-1,247,655, g75:-2,137,744 |

## Response times (all requests, seconds; first play)

| target | profile | n | p50 | p95 | p99 | max | plan p99 | plan max | exposures max |
|---|---|---|---|---|---|---|---|---|---|
| net | standard | 27274 | 0.0176 | 0.0306 | 0.0525 | 0.1849 | 0.1835 | 0.1835 | 0.1045 |
| net | shared | 27412 | 0.0175 | 0.037 | 0.0587 | 0.5458 | 0.5458 | 0.5458 | 0.0844 |
| net | staggered | 18753 | 0.0172 | 0.0375 | 0.0597 | 0.179 | 0.1338 | 0.1338 | 0.179 |
| g50 | standard | 28487 | 0.0061 | 0.0257 | 0.0514 | 0.503 | 0.503 | 0.503 | 0.095 |
| g50 | shared | 29374 | 0.0126 | 0.0471 | 0.0874 | 0.4622 | 0.4622 | 0.4622 | 0.1833 |
| g50 | staggered | 19631 | 0.0124 | 0.0234 | 0.0458 | 0.2078 | 0.2078 | 0.2078 | 0.0716 |
| g75 | standard | 28495 | 0.0062 | 0.0259 | 0.0549 | 0.2462 | 0.2462 | 0.2462 | 0.0514 |
| g75 | shared | 29383 | 0.0126 | 0.0472 | 0.0867 | 0.5279 | 0.5279 | 0.5279 | 0.1745 |
| g75 | staggered | 19597 | 0.0124 | 0.0242 | 0.0446 | 0.2782 | 0.2782 | 0.2782 | 0.067 |

## Problems

- g50 standard 709605040: worse than net by 2,190,897
- g75 standard 709605040: worse than net by 4,635,120
- net shared: a response took 0.5458 s (bar 0.5 s; a risk if baseline shows it too)
- g50 standard: a response took 0.503 s (bar 0.5 s; a risk if baseline shows it too)
- g75 shared: a response took 0.5279 s (bar 0.5 s; a risk if baseline shows it too)
