"""Which release closes an exposure: the oldest released, not yanked version
newer than the one run that lies outside every range of the advisory."""
from bisect import bisect_left, bisect_right

_CACHE_LIMIT = 400000


def fix_target(state, adv, vt, text):
    """Return (order key, text as released) of the oldest release newer than
    `vt`, not yanked, outside all ranges of `adv`; None when there is none.
    `text` is the spelling of `vt` in the exposure: it is the cache key because a
    string remembers its hash, which a long order key does not."""
    rel = state.releases.get(adv.pkey)
    if rel is None:
        return None
    vers = rel.vers
    n = len(vers)
    gen = (n, len(rel.yanked))
    cache = state.fix_cache
    ckey = (adv.id, text)
    hit = cache.get(ckey)
    if hit is not None and hit[0] == gen:
        return hit[1]
    yanked = rel.yanked
    i = bisect_right(vers, vt)
    result = None
    while i < n:
        r = vers[i]
        jump = None
        for lo, hi in adv.ranges:
            if lo <= r < hi and (jump is None or hi > jump):
                jump = hi
        if jump is None:
            if r not in yanked:
                result = (r, rel.strs[i])
                break
            i += 1
            continue
        i = bisect_left(vers, jump, i)
    if len(cache) >= _CACHE_LIMIT:
        cache.clear()
    cache[ckey] = (gen, result)
    return result


def joinable(state, adv, vt, group_keys):
    """The oldest key in `group_keys` newer than `vt` outside every range of
    `adv` (such keys are released and not yanked), or None."""
    best = None
    for k in group_keys:
        if k > vt and not adv.covers(k) and (best is None or k < best):
            best = k
    return best
