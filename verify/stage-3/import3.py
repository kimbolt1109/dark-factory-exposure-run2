"""Import of stage-3 documents (fix cycle 1: the importer cuts the payload text from the raw body when its digest matches).
python -I import3.py --phase main|after --base URL --dir DIR
 main : drives a quarter with requirements/history/keyed answers, exports it, then imports into a reset service: the exact export,
        a reformatted copy, trailing whitespace, a tampered payload, a tampered digest, bodies that are not exports (each must be
        422 with the state left as it was, or a correct import never a wrong state); writes the state fingerprint after the exact import.
 after: (after a restart / kill of the service) the fingerprint and stored replays equal what main wrote.
Rows: S3-20..S3-23 (import, replays, history, continuation)."""
import argparse
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lib3  # noqa: E402,F401
import lib  # noqa: E402
import scn3  # noqa: E402
from lib import F, SC, O, ERR, call, world, reset, scrub  # noqa: E402
from lib3 import req, is_err  # noqa: E402
from upgrade3 import read_everything  # noqa: E402

FAILS = []
KEYED = []


def bad(msg):
    FAILS.append(scrub(msg)[:600])


def fp(top, deps_):
    r = read_everything(None, top, deps_)
    return hashlib.sha256(json.dumps({str(k): v for k, v in r.items()}, sort_keys=True, default=str).encode()).hexdigest(), r


def keyed(method_path, body, tok, key):
    r = call('POST', method_path, body, token=tok, key=key)
    KEYED.append({'path': method_path, 'body': body, 'token': tok, 'key': key, 'status': r.s, 'text': r.text})
    return r


def build():
    s = scn3.S(scn3.deps(3, windows=list(range(7))))
    s.rels('libz', ['1.0.0', '1.1.0', '2.0.0'], 0)
    s.rel('api', '1.0.0', 0, requires=[req('libz', '1.0.0', '2.0.0')])
    s.rel('api', '2.0.0', 0, requires=[req('libz', '1.1.0', '2.0.0')])
    s.rel('wk', '1.0.0', 0, requires=[req('libz', '1.0.0', None), req('api', None, None)])
    s.scan('e1', [('api', '1.0.0'), ('libz', '1.0.0'), ('wk', '1.0.0')], 1)
    s.scan('e2', [('libz', '1.0.0')], 1)
    s.fixed('A1', 'libz', '1.1.0', sev=90, day=2)
    s.change('e2', 3, criticality=5)
    s.exploit('A1', 4)
    s.yank('libz', '2.0.0', 4)
    s.freeze('e2', 5, 8, 5)
    s.plan(6, 3, exact=False)
    s.scan('e3', [('api', '1.0.0')], 7)
    # keyed answers that must replay after an import
    keyed('/releases', {'ecosystem': 'wren', 'package': 'kk', 'version': '1.0.0', 'day': 8, 'requires': [req('libz', '1.0.0', None)]}, F, 'imp3-key-a')
    keyed('/releases', {'ecosystem': 'wren', 'package': 'kk', 'version': '1.0.0', 'day': 8, 'requires': [req('libz', '1.0.0', None)]}, F, 'imp3-key-b')  # 409 answer, stored too
    keyed('/deployments/e3/scans', {'day': 8, 'packages': [{'ecosystem': 'wren', 'package': 'api', 'version': '1.0.0'}]}, SC, 'imp3-key-c')
    return s


def import_text(text):
    return call('POST', '/_test/import', raw=text)


def other_world():
    reset(world(teams=[{'team_id': 'zz', 'token': 'zzzzaaaa'}],
                deployments=[{'deployment_id': 'zz1', 'team_id': 'zz', 'criticality': 1, 'windows': [0]}]))


def replays_ok(tag):
    for rec in KEYED:
        r = call('POST', rec['path'], rec['body'], token=rec['token'], key=rec['key'])
        if not (r.s == rec['status'] and r.text == rec['text']):
            bad('S3-21 %s: stored answer for key %s not repeated exactly: %r vs %s %s' % (tag, rec['key'], r, rec['status'], rec['text'][:80]))


def main_phase(d):
    s = build()
    top = s.m.day
    deps_ = ['e1', 'e2', 'e3']
    f0, before = fp(top, deps_)
    ex = call('GET', '/_test/export')
    if ex.s != 200:
        bad('S3-22 export %r' % ex)
        return
    E = ex.text
    doc = json.loads(E)
    # variants
    var = {}
    var['exact'] = E
    var['reformatted-indent'] = json.dumps(doc, indent=2)
    var['reformatted-sorted-spaced'] = json.dumps(doc, sort_keys=True, separators=(', ', ': '))
    var['trailing-newline'] = E + '\n'
    var['leading-space'] = ' ' + E
    cut_head = '{"format":"%s","digest":"%s","payload":' % (doc['format'], doc['digest'])
    ok_head = E.startswith(cut_head)
    if not ok_head:
        bad('driver: export does not start with the compact head: %s' % E[:120])
    ptext = E[len(cut_head):-1]
    # tampered payload text, digest left: change a criticality digit / a day
    t1 = ptext.replace('"criticality":5', '"criticality":4', 1)
    if t1 == ptext:
        t1 = ptext.replace('"criticality":', '"criticality":9', 1)
    var['tampered-payload'] = cut_head + t1 + '}'
    var['tampered-digest'] = E.replace(doc['digest'], ('0' if doc['digest'][0] != '0' else '1') + doc['digest'][1:], 1)
    var['truncated'] = E[:-40]
    var['doubled'] = E + E
    var['garbage-after'] = E + ' x'
    var['payload-as-string'] = json.dumps({'format': doc['format'], 'digest': doc['digest'], 'payload': ptext})
    d2 = dict(doc); d2['extra'] = 1
    var['extra-key'] = json.dumps(d2)
    d3 = dict(doc); d3.pop('digest')
    var['missing-digest'] = json.dumps(d3)
    var['digest-number'] = json.dumps(dict(doc, digest=5))
    var['payload-null'] = json.dumps(dict(doc, payload=None))
    var['empty-object'] = '{}'
    var['array'] = '[]'
    var['not-json'] = 'not json'
    var['empty'] = ''
    var['other-format'] = json.dumps(dict(doc, format='exposure-export-x'))
    # a payload whose text differs from the canonical one but whose digest is made over that very text (self-consistent, not what the service writes)
    spaced = json.dumps(json.loads(ptext), sort_keys=True, separators=(', ', ': '))
    var['self-consistent-reformatted'] = json.dumps({'format': doc['format'], 'digest': hashlib.sha256(spaced.encode()).hexdigest(), 'payload': json.loads(ptext)}, separators=(',', ':'))
    # same, with the head compact and the payload text spaced, digest over the spaced text: the importer's fast path takes it
    var['compact-head-spaced-payload'] = '{"format":"%s","digest":"%s","payload":%s}' % (doc['format'], hashlib.sha256(spaced.encode()).hexdigest(), spaced)
    # payload text with a duplicated key (last one wins in the parse), digest over that text
    dup = ptext[:-1] + ',"history":[]}'
    var['duplicate-key-self-consistent'] = '{"format":"%s","digest":"%s","payload":%s}' % (doc['format'], hashlib.sha256(dup.encode()).hexdigest(), dup)
    # crafted documents with a CORRECT digest whose advisory id is outside the id grammar (the id is rewritten everywhere it occurs)
    BAD_IDS = {'quote': 'A"x', 'backslash': 'A\\x', 'newline': 'A\nx', 'tab': 'A\tx', 'ctrl01': 'A\u0001x', 'del': 'A\u007fx', 'nonascii': 'A\u00e9x', 'astral': 'A\U0001F600',
               'empty': '', 'space': 'a b', 'too-long': 'A' * 65, 'brace': 'A}x', 'comma': 'A,x', 'bracket': 'A]x', 'slash': 'A/x', 'ar-digit': '\u0661\u0662'}
    n_ref = ptext.count('"A1"')
    if n_ref < 2:
        bad('driver: advisory id A1 occurs %d times in the payload text' % n_ref)
    def crafted(adv_id):
        cut = ptext.replace('"A1"', json.dumps(adv_id))
        return '{"format":"%s","digest":"%s","payload":%s}' % (doc['format'], hashlib.sha256(cut.encode('utf-8')).hexdigest(), cut)
    for k, v in BAD_IDS.items():
        var['crafted-id-' + k] = crafted(v)
    var['crafted-id-good-renamed'] = crafted('Z.9:_-x')
    var['crafted-id-64-chars'] = crafted('B' * 64)
    must_422 = {'tampered-payload', 'tampered-digest', 'truncated', 'doubled', 'garbage-after', 'payload-as-string', 'extra-key', 'missing-digest',
                'digest-number', 'payload-null', 'empty-object', 'array', 'not-json', 'empty', 'other-format'} | {'crafted-id-' + k for k in BAD_IDS}
    must_ok = {'exact', 'reformatted-indent', 'trailing-newline', 'leading-space'}
    report = {}
    for name, text in var.items():  # reformatted-sorted-spaced reorders payload keys: the digest is over the payload text, so 422 is right (same as the BLOCK revision)
        other_world()
        fa, _ = fp(0, ['zz1'])
        r = import_text(text)
        report[name] = r.s
        if name in must_422:
            if not is_err(r, 422, 'validation_failed'):
                bad('S3-20 import of %s: expected 422 validation_failed, got %r' % (name, r))
            fb, _ = fp(0, ['zz1'])
            if fa != fb:
                bad('S3-20 a refused import (%s) changed the state' % name)
            if r.s == 422:
                continue
        if name in must_ok and r.s != 204:
            bad('S3-20 import of %s: expected 204, got %r' % (name, r))
        if r.s == 204:
            f1, after = fp(top, deps_)
            if name in must_ok or name == 'compact-head-spaced-payload' or name == 'self-consistent-reformatted':
                if f1 != f0:
                    for a in sorted(k for k in before if k != 'now'):
                        if before[a] != after[a]:
                            bad('S3-22 import of %s: as_of=%s differs from the exported state: %s' % (name, a, str(after[a])[:140]))
                            break
                    else:
                        bad('S3-22 import of %s: present state differs from the exported state' % name)
            # whatever was accepted must export to a document that imports again to the same state
            ex2 = call('GET', '/_test/export')
            if ex2.s == 200:
                try:
                    json.loads(ex2.text)
                except ValueError:
                    bad('S3-22 import of %s: the export of the imported state is not valid JSON' % name)
            if ex2.s != 200:
                bad('S3-22 export after import of %s: %r' % (name, ex2))
            else:
                other_world()
                r2 = import_text(ex2.text)
                if r2.s != 204:
                    bad('S3-22 the export after the import of %s does not import: %r' % (name, r2))
                else:
                    f2, _ = fp(top, deps_)
                    if f2 != f1:
                        bad('S3-22 import of %s: export then import changed the state' % name)
            if name == 'exact':
                other_world()
                import_text(E)
                ex3 = call('GET', '/_test/export')
                if ex3.text != E:
                    bad('S3-22 the export of an imported export is not the same text (%d vs %d bytes)' % (len(ex3.text), len(E)))
                replays_ok('after exact import')
    # final state: exact import, for the restart / kill phases
    other_world()
    r = import_text(E)
    if r.s != 204:
        bad('S3-20 final exact import %r' % r)
    f1, _ = fp(top, deps_)
    replays_ok('final')
    # the quarter continues
    r = call('POST', '/releases', {'ecosystem': 'wren', 'package': 'late', 'version': '1.0.0', 'day': top - 1}, token=F)
    if not (r.s == 409 and r.code() == 'stale_time'):
        bad('S3-23 stale_time after import: %r' % r)
    json.dump({'fp': f1, 'top': top, 'deps': deps_, 'keyed': KEYED}, open(os.path.join(d, 'imp3.json'), 'w'))
    print(json.dumps({'phase': 'main', 'variants': report, 'failures': FAILS}))
    return 1 if FAILS else 0


def after_phase(d):
    st = json.load(open(os.path.join(d, 'imp3.json')))
    KEYED[:] = st['keyed']
    f, _ = fp(st['top'], st['deps'])
    if f != st['fp']:
        bad('S3-19 state after restart/kill differs from the state after the import')
    replays_ok('after restart/kill')
    r = call('POST', '/releases', {'ecosystem': 'wren', 'package': 'late', 'version': '1.0.0', 'day': st['top'] - 1}, token=F)
    if not (r.s == 409 and r.code() == 'stale_time'):
        bad('S3-23 stale_time after restart: %r' % r)
    print(json.dumps({'phase': 'after', 'failures': FAILS}))
    return 1 if FAILS else 0


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--phase', required=True)
    ap.add_argument('--base', required=True)
    ap.add_argument('--dir', default='.')
    a = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    lib.svc = lib.Svc(a.base)
    sys.exit(main_phase(a.dir) if a.phase == 'main' else after_phase(a.dir))
