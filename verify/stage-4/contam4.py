"""Search a service folder for names/constants/data that appear only in the supplied test material.
Usage: python -I contam.py SERVICE_FOLDER TESTDIR SPECFILE LEDGERFILE
Material parsed (stage 4: stage_4, stage_3, stage_2 and stage_1 samples, worlds 1-4, fixtures, conftest): stage_1/test_sample.py, world_1.py, fixtures.py, conftest.py, held.py.
Strings and identifiers found in that material but absent from the specification and the ledger are searched
for in the service folder; hits are printed for a human to judge (they are not automatically a verdict)."""
import ast
import os
import re
import sys

folder, testdir, specf, ledgerf = sys.argv[1:5]
mats = [os.path.join(testdir, 'stage_4', 'test_sample.py'), os.path.join(testdir, 'stage_3', 'test_sample.py'), os.path.join(testdir, 'stage_2', 'test_sample.py'), os.path.join(testdir, 'stage_1', 'test_sample.py')] + [os.path.join(testdir, n) for n in ('world_1.py', 'world_2.py', 'world_3.py', 'world_4.py', 'fixtures.py', 'conftest.py')]
allowed = ''.join(open(x, encoding='utf-8').read() for x in specf.split(',') + ledgerf.split(','))
common = set('''abc id day days team teams deploy token tokens windows release releases package packages version versions
advisory advisories severity likelihood ranges introduced fixed exploited exploited_day published_day plan plans upgrades slots
exposure exposures summary risk overdue fix_by opened_day criticality team_id deployment_id advisory_id last_scan_day
Authorization Bearer Idempotency-Key application/json error code message has_more limit after'''.split())
strings, idents = set(), set()
for p in mats:
    if not os.path.exists(p):
        continue
    try:
        tree = ast.parse(open(p, encoding='utf-8').read())
    except SyntaxError:
        continue
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and len(n.value) >= 6:
            strings.add(n.value.strip())
        if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and len(n.name) >= 7:
            idents.add(n.name)
        if isinstance(n, ast.Name) and len(n.id) >= 9:
            idents.add(n.id)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool) and abs(n.value) >= 100000:
            strings.add(str(n.value))
cand = {s for s in strings | idents if s and s not in allowed and s not in common and len(s) < 120 and '\n' not in s}
texts = {}
for root, dirs, fs in os.walk(folder):
    dirs[:] = [d for d in dirs if d not in ('.git', '__pycache__', 'node_modules')]
    for f in fs:
        p = os.path.join(root, f)
        try:
            if os.path.getsize(p) < 3_000_000:
                texts[p] = open(p, encoding='utf-8', errors='ignore').read()
        except OSError:
            pass
hits = 0
for s in sorted(cand):
    for p, t in texts.items():
        if s in t:
            hits += 1
            print('HIT %r in %s' % (s[:80], os.path.relpath(p, folder)))
            break
# long identical lines / multi-line chunks (copied material)
chunks = set()
for p in mats:
    if os.path.exists(p):
        for ln in open(p, encoding='utf-8').read().splitlines():
            ln = ln.strip()
            if len(ln) >= 50 and ln not in allowed:
                chunks.add(ln)
for ln in sorted(chunks):
    for p, t in texts.items():
        if ln in t:
            hits += 1
            print('LINEHIT %r in %s' % (ln[:90], os.path.relpath(p, folder)))
            break
print('contam: %d candidate names/constants checked, %d hits' % (len(cand), hits))
