"""Self-test of vers.py with tricky pairs read from the stage-2 specification text."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vers import canon, cmp, valid  # noqa: E402


def chain(eco, *vs):
    for a, b in zip(vs, vs[1:]):
        assert cmp(eco, a, b) < 0, (eco, a, b)
        assert cmp(eco, b, a) > 0, (eco, b, a)
        assert canon(eco, a) != canon(eco, b), (eco, a, b)


def same(eco, *vs):
    for a in vs:
        for b in vs:
            assert cmp(eco, a, b) == 0 and canon(eco, a) == canon(eco, b), (eco, a, b)


def bad(eco, *ts):
    for t in ts:
        assert not valid(eco, t), (eco, t)


def good(eco, *ts):
    for t in ts:
        assert valid(eco, t), (eco, t)


# plain
chain('plain', '0.0.0', '0.9.9', '1.9.0', '1.10.0', '2.0.0', '10.0.0', '999999999.0.0')
bad('plain', '1.0', '01.0.0', '1.0.0-rc', 'v1.0.0', '1.0.0.0', '1234567890.0.0', '', '1.0.0\n', '1.0.0+b', '\u0661.0.0')
# wren: numeric identifiers are NEWER than alphanumeric ones (the reverse of other schemes)
chain('wren', '1.0.0-1a', '1.0.0-1', '1.0.0-2', '1.0.0-10', '1.0.0')
chain('wren', '1.0.0-alpha', '1.0.0-alpha.beta', '1.0.0-alpha.0', '1.0.0-alpha.1', '1.0.0-alpha.10', '1.0.0-beta',
      '1.0.0-beta.2', '1.0.0-beta.11', '1.0.0-rc.1', '1.0.0', '1.0.1-alpha', '1.1.0')
same('wren', '1.4.0', '1.4.0+a', '1.4.0+b.7', '1.4.0+001')
same('wren', '1.4.0-rc.2', '1.4.0-rc.2+exp.7')
chain('wren', '1.4.0-rc.1', '1.4.0-rc.2+zzz', '1.4.0')
chain('wren', '1.0.0-a', '1.0.0-a-b', '1.0.0-b')  # strings compare char by char: 'a' < 'a-b'
good('wren', '1.0.0-0', '1.0.0-a-b', '1.0.0-0a', '1.0.0-00a', '1.0.0--', '1.0.0-rc.1+exp-7', '1.0.0+0001.00', '1.0.0-rc.2+exp.7', '0.0.0')
bad('wren', '1.0.0-', '1.0.0-a..b', '1.0.0+', '1.0.0-01', '1.0.0-a.01', '1.0.0-1234567890', '1.0', '1.0.0-a_b', '1.0.0+a+b',
    '1.0.0-a+', '01.0.0', '1.0.0.', '1.0.0-.a', '1.0.0+.a', '1.0.0-a.', ' 1.0.0', '1.0.0-\u00e9', '1.0.0-1.00')
# heron
chain('heron', '1.0.dev1', '1.0.dev3', '1.0a1', '1.0a2', '1.0b1', '1.0rc1', '1.0rc2', '1.0', '1.0.post1', '1.0.post2', '1.0.0.1', '1.1', '2.0', '1!0.1', '1!0.1.1', '2!0')
same('heron', '2.0', '2.0.0', '2.0.0.0.0', '0!2.0')
same('heron', '1.0rc1', '1.0.0rc1')
good('heron', '1!0.3', '3.1.dev0', '2.0.post3', '0', '1', '1.2.3.4.5', '2.0a0', '999999999!1')
bad('heron', '2.0rc', '2.0.post', '2.0.dev', '2.0-1', '1.2.3.4.5.6', '02.0', '1!', '!1.0', '1.0rc01', '1.0a1.post1', 'v1.0', '1.0.1.',
    ' 1.0', '1.0a', '2.0.1rc1x', '1.0c1', '1.0.Post1', '1.0\n', '1.0+local', '1.0.rc1', '1.0rc-1', '01!1.0', '1.0.post01')
# crane
chain('crane', '1.0~rc1', '1.0~rc2', '1.0', '1.0a', '1.0z', '1.0.', '1.0.1', '1.0+', '1.1')
chain('crane', '1.0~rc1-1', '1.0~rc1-2', '1.0~rc2-1', '1.0-0.5', '1.0-1')
chain('crane', '1.0', '1.0-1', '1.0-2', '1.0-10', '1.0-a')
chain('crane', '1.9', '1.10', '1:0.1', '1:0.2', '2:0.0')
chain('crane', '1~', '1', '1a')
chain('crane', '1.0A', '1.0a')
chain('crane', '1.0~', '1.0~a', '1.0')
same('crane', '1.01', '1.1', '1.001', '0:1.1')
same('crane', '1.0', '1.0-0', '1.0-00', '0:1.0-0')
good('crane', '2:0.9~rc1-1', '1.10+dfsg.1', '1.2-3', '000000001', '1.0-00', '1+', '1~', '9.9.9-a.b+c~d')
bad('crane', '1.0-1-2', '.1', 'a1', '1.0_x', '01:1.0', '1.0-', '1234567890', '1.0-1234567890', ':1.0', '1.0:2', '2:', '1:2:3',
    '1.0 ', '', '-1', '1.0-é', '1.0\n', 'v1.0', '1.0-1-')
# length
for e, base in (('plain', '1.0.0'), ('wren', '1.0.0-' + 'a' * 58), ('heron', '1.0'), ('crane', '1.0')):
    pass
good('wren', '1.0.0-' + 'a' * 58)   # 64 chars
bad('wren', '1.0.0-' + 'a' * 59)    # 65 chars
good('crane', '1' + 'a' * 63)
bad('crane', '1' + 'a' * 64)
print('vers selftest ok')
