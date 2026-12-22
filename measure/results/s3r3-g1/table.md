# MEASURE round s3r3-g1

Loss: lower is better. Score: supplied `quarter_score` against the starting policy's loss on the same seed (the measurement's own reference build). 'change' = target loss minus baseline loss, same seed.

## Profile standard

| seed | start loss (ref build) | net loss | net score | net audit/det | group loss | group score | group audit/det | gstrict loss | gstrict score | gstrict audit/det | change vs net |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 915521840 | 208,710,869 | 157,500,690 | 24.5 | pass/once | 152,614,268 | 26.9 | pass/once | 163,374,792 | 21.7 | pass/once | group:-4,886,422, gstrict:+5,874,102 |
| 896038306 | 229,665,542 | 167,773,228 | 26.9 | pass/once | 175,079,323 | 23.8 | pass/once | 169,464,763 | 26.2 | pass/once | group:+7,306,095, gstrict:+1,691,535 |
| 709605040 | 230,519,668 | 142,185,210 | 38.3 | pass/once | 146,817,708 | 36.3 | pass/once | 155,346,663 | 32.6 | pass/once | group:+4,632,498, gstrict:+13,161,453 |

## Profile shared

| seed | start loss (ref build) | net loss | net score | net audit/det | group loss | group score | group audit/det | gstrict loss | gstrict score | gstrict audit/det | change vs net |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 140357603 | 321,755,776 | 227,963,511 | 29.2 | pass/once | 205,065,607 | 36.3 | pass/once | 213,778,053 | 33.6 | pass/once | group:-22,897,904, gstrict:-14,185,458 |
| 365979371 | 186,978,885 | 167,793,435 | 10.3 | pass/once | 157,827,266 | 15.6 | pass/once | 162,454,244 | 13.1 | pass/once | group:-9,966,169, gstrict:-5,339,191 |
| 658192620 | 375,956,979 | 332,585,949 | 11.5 | pass/once | 331,138,840 | 11.9 | pass/once | 345,145,252 | 8.2 | pass/once | group:-1,447,109, gstrict:+12,559,303 |

## Profile staggered

| seed | start loss (ref build) | net loss | net score | net audit/det | group loss | group score | group audit/det | gstrict loss | gstrict score | gstrict audit/det | change vs net |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 8215307 | 263,106,933 | 206,263,220 | 21.6 | pass/once | 196,147,328 | 25.4 | pass/once | 205,643,397 | 21.8 | pass/once | group:-10,115,892, gstrict:-619,823 |
| 675072646 | 260,216,609 | 214,289,189 | 17.6 | pass/once | 212,484,003 | 18.3 | pass/once | 214,477,755 | 17.6 | pass/once | group:-1,805,186, gstrict:+188,566 |

## Response times (all requests, seconds; first play)

| target | profile | n | p50 | p95 | p99 | max | plan p99 | plan max | exposures max |
|---|---|---|---|---|---|---|---|---|---|
| net | standard | 27274 | 0.0176 | 0.0306 | 0.0525 | 0.1849 | 0.1835 | 0.1835 | 0.1045 |
| net | shared | 27412 | 0.0175 | 0.037 | 0.0587 | 0.5458 | 0.5458 | 0.5458 | 0.0844 |
| net | staggered | 18753 | 0.0172 | 0.0375 | 0.0597 | 0.179 | 0.1338 | 0.1338 | 0.179 |
| group | standard | 28497 | 0.006 | 0.0208 | 0.0506 | 0.3857 | 0.3857 | 0.3857 | 0.1165 |
| group | shared | 29442 | 0.007 | 0.0252 | 0.0534 | 0.3922 | 0.3922 | 0.3922 | 0.039 |
| group | staggered | 19674 | 0.0121 | 0.027 | 0.0468 | 0.1941 | 0.1941 | 0.1941 | 0.0552 |
| gstrict | standard | 28500 | 0.006 | 0.0189 | 0.0489 | 0.2016 | 0.2016 | 0.2016 | 0.0635 |
| gstrict | shared | 29491 | 0.0069 | 0.0258 | 0.0527 | 0.3006 | 0.3006 | 0.3006 | 0.0636 |
| gstrict | staggered | 19581 | 0.0121 | 0.0263 | 0.0465 | 0.1999 | 0.1999 | 0.1999 | 0.0433 |

## Problems

- group standard 896038306: worse than net by 7,306,095
- gstrict standard 896038306: worse than net by 1,691,535
- group standard 709605040: worse than net by 4,632,498
- gstrict standard 709605040: worse than net by 13,161,453
- gstrict standard 915521840: worse than net by 5,874,102
- gstrict shared 658192620: worse than net by 12,559,303
- gstrict staggered 675072646: worse than net by 188,566
- net shared: a response took 0.5458 s (bar 0.5 s; a risk if baseline shows it too)
