# Stage 4 round 2 (record only), model phase: group75 against net

| profile | seed | reference loss | net loss | group75 loss | change vs net | net score | group75 score | audit | max resp net / group75 (s) |
|---|---|---|---|---|---|---|---|---|---|
| interrupted | 261809208 | 338,197,858 | 276,651,027 | 233,759,335 | -42,891,692 | 18.2 | 30.9 | pass | 0.2287 / 0.3407 |
| interrupted | 284592900 | 383,841,085 | 308,751,407 | 281,607,502 | -27,143,905 | 19.6 | 26.6 | pass | 0.3448 / 0.3094 |
| staggered | 198709713 | 245,741,418 | 212,846,804 | 188,043,198 | -24,803,606 | 13.4 | 23.5 | pass | 0.809 / 0.4486 |
| shared | 138059350 | 278,736,189 | 218,837,134 | 201,753,980 | -17,083,154 | 21.5 | 27.6 | pass | 0.7541 / 0.4904 |
| standard | 237851412 | 297,498,234 | 231,042,721 | 220,726,997 | -10,315,724 | 22.3 | 25.8 | pass | 0.2803 / 0.3807 |
| staggered | 114477156 | 357,653,584 | 306,351,951 | 297,090,271 | -9,261,680 | 14.3 | 16.9 | pass | 0.3591 / 0.4347 |
| standard | 543524966 | 228,787,451 | 166,312,005 | 164,967,901 | -1,344,104 | 27.3 | 27.9 | pass | 0.3358 / 0.4601 |
| shared | 315816626 | 359,475,655 | 280,406,154 | 283,252,766 | +2,846,612 | 22.0 | 21.2 | pass | 0.2507 / 0.5798 |

group75 lower than net on 7 of 8 seeds, worse on 1; mean score net 19.8, group75 25.1.

Source: builder's stage-4 7e3a946 plus the group75 patch (measure/candidates/group_phase.patch); in-process plays, one per seed, 2 at once beside other work on the host (the two standard seeds ran earlier in a separate batch). Not adopted: worse than net on shared 315816626 (better-or-equal rule), and not measured on fresh seeds. Max response 0.5798 s on that seed was taken under host load; net's own maxima on the same seeds reached 0.809 s in round 1.
