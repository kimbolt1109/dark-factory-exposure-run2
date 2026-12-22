# Stage 4 round 2, model phase: group50 against net

In-process plays (no docker), one play per seed, the same 8 seeds as round 1 (`s4m`), builder's stage-4 source 7e3a946 plus the group50 patch (measure/candidates/group_phase.patch). Score against the reference loss of the same seed (round 1 table). Plays ran 2 at once, beside the verifier's functional run.

| profile | seed | reference loss | net loss | group50 loss | change vs net | net score | group50 score | audit | max resp net / group50 (s) |
|---|---|---|---|---|---|---|---|---|---|
| interrupted | 261809208 | 338,197,858 | 276,651,027 | 232,491,601 | -44,159,426 | 18.2 | 31.3 | pass | 0.2287 / 0.3754 |
| interrupted | 284592900 | 383,841,085 | 308,751,407 | 278,810,748 | -29,940,659 | 19.6 | 27.4 | pass | 0.3448 / 0.5612 |
| shared | 138059350 | 278,736,189 | 218,837,134 | 201,627,115 | -17,210,019 | 21.5 | 27.7 | pass | 0.7541 / 0.4079 |
| shared | 315816626 | 359,475,655 | 280,406,154 | 282,645,024 | +2,238,870 | 22.0 | 21.4 | pass | 0.2507 / 0.7667 |
| staggered | 114477156 | 357,653,584 | 306,351,951 | 294,459,233 | -11,892,718 | 14.3 | 17.7 | pass | 0.3591 / 0.369 |
| staggered | 198709713 | 245,741,418 | 212,846,804 | 188,158,283 | -24,688,521 | 13.4 | 23.4 | pass | 0.809 / 0.3886 |
| standard | 237851412 | 297,498,234 | 231,042,721 | 223,873,954 | -7,168,767 | 22.3 | 24.7 | pass | 0.2803 / 0.3681 |
| standard | 543524966 | 228,787,451 | 166,312,005 | 164,270,810 | -2,041,195 | 27.3 | 28.2 | pass | 0.3358 / 0.2784 |

group50 lower than net on 7 of 8 seeds, worse on 1; mean score net 19.8, group50 25.2.
