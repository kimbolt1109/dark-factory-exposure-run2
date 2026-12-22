# Stage 4 round 1, model phase: reference against net

In-process plays (no docker) of the supplied world_4 against the stage-4 service folder's own process; one play per seed; 8 seeds (2 per profile), seeds from sha256 of `s4m:<profile>:<i>`. Score: supplied `quarter_score` against the reference loss of the same seed. Max response is the slowest answer of the play; plays shared the host with other work (see the message).

| profile | seed | reference loss | rerun on 7e3a946 | net loss | change | score | audit | max resp ref / net (s) |
|---|---|---|---|---|---|---|---|---|
| interrupted | 261809208 | 338,197,858 | same | 276,651,027 | -61,546,831 | 18.2 | pass | 0.3804 / 0.2287 |
| interrupted | 284592900 | 383,841,085 | not run | 308,751,407 | -75,089,678 | 19.6 | pass | 0.3611 / 0.3448 |
| shared | 138059350 | 278,736,189 | same | 218,837,134 | -59,899,055 | 21.5 | pass | 0.6503 / 0.7541 |
| shared | 315816626 | 359,475,655 | same | 280,406,154 | -79,069,501 | 22.0 | pass | 0.3273 / 0.2507 |
| staggered | 114477156 | 357,653,584 | not run | 306,351,951 | -51,301,633 | 14.3 | pass | 0.6123 / 0.3591 |
| staggered | 198709713 | 245,741,418 | same | 212,846,804 | -32,894,614 | 13.4 | pass | 0.5272 / 0.809 |
| standard | 237851412 | 297,498,234 | same | 231,042,721 | -66,455,513 | 22.3 | pass | 0.3291 / 0.2803 |
| standard | 543524966 | 228,787,451 | same | 166,312,005 | -62,475,446 | 27.3 | pass | 0.5435 / 0.3358 |

Net lower than the reference on 8 of 8 seeds; mean score 19.8.
