"""Which release closes an exposure: the oldest released version newer than the
one run that lies outside every range of the advisory (spec section 14)."""
from bisect import bisect_left, bisect_right

_CACHE_LIMIT = 400000


def fix_target(state, adv, vt):
    """Return the version text of the oldest release newer than `vt` outside
    all ranges of `adv`, or None when there is none."""
    rel = state.releases.get(adv.package)
    if rel is None:
        return None
    vers = rel.vers
    n = len(vers)
    cache = state.fix_cache
    key = (adv.id, vt)
    hit = cache.get(key)
    if hit is not None and hit[0] == n:
        return hit[1]
    i = bisect_right(vers, vt)
    result = None
    while i < n:
        r = vers[i]
        jump = None
        for lo, hi in adv.ranges:
            if lo <= r < hi and (jump is None or hi > jump):
                jump = hi
        if jump is None:
            result = rel.strs[i]
            break
        i = bisect_left(vers, jump, i)
    if len(cache) >= _CACHE_LIMIT:
        cache.clear()
    cache[key] = (n, result)
    return result
