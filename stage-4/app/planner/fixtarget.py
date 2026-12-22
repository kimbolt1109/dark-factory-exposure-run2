"""Which release closes an exposure: the oldest released, not yanked version
newer than the one run that lies outside every range of the advisory."""
from bisect import bisect_left, bisect_right

_CACHE_LIMIT = 20000
MISS = object()


def refresh(state):
    """Forget remembered fix targets of advisories whose package has had a
    release or a yank since they were made. Call before reading `adv.fixc`."""
    gens = {k: (len(r.vers), len(r.yanked)) for k, r in state.releases.items()}
    for adv in state.advs.values():
        g = gens.get(adv.pkey)
        if adv.fixg != g:
            adv.fixc = {}
            adv.fixg = g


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
    if adv.fixg != gen:
        adv.fixc = {}
        adv.fixg = gen
    cache = adv.fixc
    hit = cache.get(text, MISS)
    if hit is not MISS:
        return hit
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
    cache[text] = result
    return result


def closing_versions(state, adv, vt, text):
    """Every release newer than `vt` (spelled `text`), not yanked, outside all
    ranges of `adv`, oldest first, as a tuple of (order key, text as released).
    Remembered with the fix target (same cache, same reset)."""
    rel = state.releases.get(adv.pkey)
    if rel is None:
        return ()
    cache = adv.fixc
    if adv.fixg != (len(rel.vers), len(rel.yanked)):
        cache = adv.fixc = {}
        adv.fixg = (len(rel.vers), len(rel.yanked))
    key = (1, text)
    got = cache.get(key)
    if got is not None:
        return got
    out = []
    vers = rel.vers
    n = len(vers)
    yanked = rel.yanked
    i = bisect_right(vers, vt)
    while i < n:
        r = vers[i]
        jump = None
        for lo, hi in adv.ranges:
            if lo <= r < hi and (jump is None or hi > jump):
                jump = hi
        if jump is None:
            if r not in yanked:
                out.append((r, rel.strs[i]))
            i += 1
            continue
        i = bisect_left(vers, jump, i)
    got = tuple(out)
    if len(cache) >= _CACHE_LIMIT:
        cache.clear()
    cache[key] = got
    return got


def joinable(state, adv, vt, group_keys):
    """The oldest key in `group_keys` newer than `vt` outside every range of
    `adv` (such keys are released and not yanked), or None."""
    best = None
    for k in group_keys:
        if k > vt and not adv.covers(k) and (best is None or k < best):
            best = k
    return best
