"""Orchestrates one verification of a stage-4 revision (one docker run at a time).

python run_stage4.py --rev <40-hex> [--repo C:\\bw\\result] [--work C:\\bw\\verify-work] [--skip-heavy] [--skip heavy,restart,s1rows,s2rows,upgrade,dash]
Steps: fresh clone at the revision; stage-1/ and stage-2/ byte-identical to the accepted revisions; docker build of stage-3/; static check and
contamination search; no-network container (2 CPUs, 3 GiB); volume runs (stage-1 plain volume, stage-2 four-ecosystem volume, stage-3 volume with
requirements/via/as_of), restart and kill phases (stage-1, stage-2, stage-3), stage-1 and stage-2 rows re-run against stage-4 (answers adapted only
for `requires`/`via` and the stage-3 walk), upgrade drives (accepted stage-2 and stage-1 images) and checks (stage-3), dashboard in a headless browser,
stage-3 rows.  The supplied stage check and the repository check are run separately (PowerShell).  Results go to <work>/<rev8>-<time>/.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time

PORT = 8080
PYIMG = 'python:3.12-slim'
S1_REV = '4661317af6d3691b1a7a1d5c320ea77638094ba7'
S1_IMG = 'exposure-s1:4661317a'
S2_REV = '80e3225056cf62ac5f108aafc8e2f08e6b8a7ace'
S2_IMG = 'exposure-s2:80e32250'
TESTDIR = r'C:\bw\starfield-buildathon-2026\challenges\exposure\test'
SPECS = r'C:\bw\starfield-buildathon-2026\challenges\exposure\spec'
S3_REV = '4b9769a0eac30d27a7ebe1369981fab309bd0e66'
S3_IMG = 'exposure-s3:4b9769a0'
S3_ROWS = None
S2_ROWS = ','.join(['S2-%d' % i for i in range(0, 27)] + ['S2-5a', 'S2-26a'] + ['S2-%d' % i for i in range(30, 39)])


def sh(args, timeout=1800, check=False, env=None):
    p = subprocess.run(args, capture_output=True, text=True, timeout=timeout, encoding='utf-8', errors='replace', env=env)
    if check and p.returncode:
        raise RuntimeError('%s failed: %s' % (args[:3], (p.stdout + p.stderr)[-800:]))
    return p


def docker(*a, **k):
    return sh(['docker'] + list(a), **k)


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument('--rev', required=True)
    ap.add_argument('--repo', default=r'C:\bw\result')
    ap.add_argument('--work', default=r'C:\bw\verify-work')
    ap.add_argument('--probes', default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    ap.add_argument('--skip-heavy', action='store_true')
    ap.add_argument('--planner-env', default='', help='sets PLANNER_STRATEGY in the container')
    ap.add_argument('--s3-rows')
    ap.add_argument('--s4-rows')
    ap.add_argument('--skip', default='', help='comma list: heavy,restart,s1rows,s2rows,upgrade,dash')
    a = ap.parse_args()
    if not re.fullmatch(r'[0-9a-f]{40}', a.rev):
        sys.exit('--rev must be the full 40-hex revision hash')
    skip = set(a.skip.split(','))
    rev8 = a.rev[:8]
    base = os.path.join(a.work, 's4-' + rev8 + '-' + time.strftime('%H%M%S'))
    os.makedirs(base, exist_ok=False)
    clone = os.path.join(base, 'clone')
    out = os.path.join(base, 'out')
    os.makedirs(out)
    log = open(os.path.join(base, 'report.txt'), 'w', encoding='utf-8')

    def say(*s):
        line = ' '.join(str(x) for x in s)
        print(line)
        log.write(line + '\n')
        log.flush()
    summary = {'rev': a.rev, 'blockers': []}
    s0 = {'stage1_diff': '', 'stage2_diff': '', 'stage3_diff': '', 'static_rc': 0, 'static': '', 'contam_hits': []}

    def block(msg):
        summary['blockers'].append(msg)
        say('BLOCKER:', msg)

    sh(['git', 'clone', '--quiet', a.repo, clone], check=True)
    sh(['git', '-C', clone, 'checkout', '--quiet', a.rev], check=True)
    head = sh(['git', '-C', clone, 'rev-parse', 'HEAD']).stdout.strip()
    say('clone HEAD', head)
    if head != a.rev:
        block('revision in the clone is %s, not %s' % (head, a.rev))
        return finish(summary, base, say)
    folder = os.path.join(clone, 'stage-4')
    if not os.path.isdir(folder):
        block('no stage-4 folder at this revision')
        return finish(summary, base, say)
    s0['stage1_diff'] = sh(['git', '-C', clone, 'diff', '--stat', S1_REV, a.rev, '--', 'stage-1']).stdout.strip()
    s0['stage2_diff'] = sh(['git', '-C', clone, 'diff', '--stat', S2_REV, a.rev, '--', 'stage-2']).stdout.strip()
    say('--- stage-1 vs 4661317:', s0['stage1_diff'] or 'identical')
    say('--- stage-2 vs 80e3225:', s0['stage2_diff'] or 'identical')
    s0['stage3_diff'] = sh(['git', '-C', clone, 'diff', '--stat', S3_REV, a.rev, '--', 'stage-3']).stdout.strip()
    say('--- stage-3 vs 4b9769a:', s0['stage3_diff'] or 'identical')
    if s0['stage3_diff']:
        block('stage-3/ differs from the accepted revision: ' + s0['stage3_diff'][:300])
    if s0['stage1_diff']:
        block('stage-1/ differs from the accepted revision: ' + s0['stage1_diff'][:300])
    if s0['stage2_diff']:
        block('stage-2/ differs from the accepted revision: ' + s0['stage2_diff'][:300])
    probes = a.probes
    p = sh([sys.executable, '-I', os.path.join(probes, 'stage-1', 'static.py'), folder])
    s0['static_rc'], s0['static'] = p.returncode, p.stdout.strip()[:600]
    say('--- static\n' + p.stdout.strip())
    if p.returncode:
        block('static check: ' + p.stdout.strip()[:500])
    specs = ','.join(os.path.join(SPECS, 'stage-%d.md' % i) for i in (1, 2, 3, 4))
    ledgers = ','.join(os.path.join(a.repo, 'ledger', n) for n in ('stage-1.md', 'stage-2.md', 'stage-3.md', 'stage-4.md') if os.path.exists(os.path.join(a.repo, 'ledger', n)))
    p = sh([sys.executable, '-I', os.path.join(probes, 'stage-4', 'contam4.py'), folder, TESTDIR, specs, ledgers])
    hits = [l for l in p.stdout.splitlines() if l.startswith(('HIT', 'LINEHIT'))]
    s0['contam_hits'] = hits[:40]
    say('--- contamination search (hits are listed for a human to judge)\n' + p.stdout.strip()[-3000:] + p.stderr[-300:])
    json.dump(s0, open(os.path.join(out, 's0.json'), 'w'))
    img = 'exposure-s4:' + rev8
    t0 = time.time()
    p = docker('build', '-t', img, folder, timeout=1800)
    say('--- docker build %.0fs rc=%d\n%s' % (time.time() - t0, p.returncode, (p.stdout + p.stderr)[-1200:]))
    if p.returncode:
        block('docker build failed')
        return finish(summary, base, say)
    name = 's4-' + rev8
    docker('rm', '-f', name)
    t_start = time.time()
    p = docker(*(['run', '-d', '--name', name, '--cpus', '2', '--memory', '3g', '--network', 'none', '-e', 'PORT=%d' % PORT] +
                 (['-e', 'PLANNER_STRATEGY=' + a.planner_env] if a.planner_env else []) + [img]))
    if p.returncode:
        block('docker run failed: ' + (p.stdout + p.stderr)[-400:])
        return finish(summary, base, say)

    def probe_container(script, args, label, target=name, timeout=3000, extra=None, env=None):
        label = re.sub(r'[^A-Za-z0-9]', '', label)
        cn = 'pr4-%s-%s' % (rev8, label)
        docker('rm', '-f', cn)
        envs = []
        if os.environ.get('PROBE_CANDIDATE') == '1':
            envs += ['-e', 'PROBE_CANDIDATE=1']
        for k, v in (env or {}).items():
            envs += ['-e', '%s=%s' % (k, v)]
        cmd = ['run', '--rm', '--name', cn, '--network', 'container:' + target, '-v', probes + ':/v:ro', '-v', out + ':/out',
               '-v', folder + ':/svc:ro'] + envs + (extra or []) + [PYIMG, 'python', '-I', script] + args
        return docker(*cmd, timeout=timeout)
    OLD = {'PROBE_STRIP_S3': '1', 'PROBE_STRIP_S4': '1'}
    OLD2 = {'PROBE_STRIP_S3': '1', 'PROBE_STRIP_S4': '1', 'PROBE_WALK_AGAIN': '1'}
    OLD3 = {'PROBE_STRIP_S4': '1'}
    B = ['--base', 'http://127.0.0.1:%d' % PORT]

    def wait_healthy(label, target=name):
        t = time.time()
        p = probe_container('/v/stage-1/probes.py', B + ['--out', '/out', '--phase', 'wait'], 'w' + label, target=target, timeout=200)
        dt = time.time() - t
        say('--- %s: wait for first healthy response: %.1fs rc=%d %s %s' % (label, dt, p.returncode, p.stdout.strip()[-200:], p.stderr.strip()[-300:]))
        return p.returncode == 0, dt

    healthy, dt = wait_healthy('initial start')
    summary['first_health_secs'] = round(time.time() - t_start, 1)
    if not healthy:
        block('no healthy response after start; logs: ' + (docker('logs', '--tail', '40', name).stdout + docker('logs', '--tail', '40', name).stderr)[-800:])
        return finish(summary, base, say)
    if time.time() - t_start > 60:
        block('start to first healthy response %.1fs > 60 s' % (time.time() - t_start))

    def alive(tag):
        st = docker('inspect', '--format', '{{.State.OOMKilled}} running={{.State.Running}}', name).stdout.strip()
        say('state after %s: OOMKilled=%s' % (tag, st))
        if not st.endswith('running=true') or st.startswith('true'):
            block('service container died or was OOM-killed during %s' % tag)
            return False
        return True

    # ---- functional stage-4 rows first (no result files needed); the full run with every result file comes last
    FUNC = ','.join('S4-%d' % i for i in list(range(4, 22)) + list(range(23, 30)) + [33, 34])
    t = time.time()
    p = probe_container('/v/stage-4/probes4.py', B + ['--out', '/out', '--rows', FUNC, '--folder', '/svc', '--json', '/out/rows4-func.json'], 's4func', timeout=3000)
    say('--- stage-4 functional probes (%.0fs) rc=%d\n%s%s' % (time.time() - t, p.returncode, p.stdout[-14000:], p.stderr[-800:]))
    open(os.path.join(base, 'probes4-func.out.txt'), 'w', encoding='utf-8').write(p.stdout + p.stderr)
    if not alive('functional stage-4 probes'):
        return finish(summary, base, say)

    # ---- volume
    hv = {k: {'complete': True, 'failures': [], 'warnings': []} for k in ('s1', 's2', 's4')}
    if not a.skip_heavy and 'heavy' not in skip:
        for prof in ('typical', 'adversarial'):
            for tag, script, extra, env in (('s1', '/v/stage-1/heavy.py', ['--strip-plain'], OLD), ('s2', '/v/stage-2/heavy2.py', [], OLD), ('s4', '/v/stage-4/heavy4.py', [], None)):
                res = hv[tag]
                t = time.time()
                fn = 'heavy-%s-%s.json' % (tag, prof)
                p = probe_container(script, B + ['--profile', prof, '--out', '/out/' + fn] + extra, 'hv%s%s' % (tag, prof), timeout=3600, env=env)
                say('--- heavy %s %s (%.0fs) rc=%d\n%s' % (tag, prof, time.time() - t, p.returncode, p.stdout[-4500:] + p.stderr[-500:]))
                f = os.path.join(out, fn)
                if os.path.exists(f):
                    r = json.load(open(f))
                    res['complete'] = res['complete'] and r['complete']
                    res['failures'] += ['[%s] %s' % (prof, x) for x in r['failures']]
                    res['warnings'] += ['[%s] %s' % (prof, x) for x in r['warnings']]
                else:
                    res['complete'] = False
                    res['failures'].append('[%s] heavy run produced no result (rc=%d): %s' % (prof, p.returncode, (p.stdout + p.stderr)[-300:]))
                say('docker stats after %s %s: %s' % (tag, prof, docker('stats', '--no-stream', '--format', '{{.MemUsage}} / cpu {{.CPUPerc}}', name).stdout.strip()))
                if not alive('heavy %s %s' % (tag, prof)):
                    break
    else:
        for k in hv:
            hv[k]['complete'] = False
            hv[k]['failures'].append('NOT RUN: volume runs skipped')
    for k in hv:
        json.dump(hv[k], open(os.path.join(out, 'heavy%s.json' % k[1]), 'w'))
    json.dump(hv['s4'], open(os.path.join(out, 'heavy3.json'), 'w'))  # heavy4 is the stage-3 volume plus the stage-4 flow

    # ---- restarts
    def phase(script, ph, label, env=None):
        args = B + ['--out', '/out', '--phase', ph] + (['--strip-plain'] if 'stage-1' in script else [])
        p = probe_container(script, args, label, timeout=900, env=env)
        try:
            j = json.loads(p.stdout.strip().splitlines()[-1])
            fl = j.get('failures', [])
        except Exception:
            fl = ['phase %s printed no result: %s' % (ph, (p.stdout + p.stderr)[-300:])]
        say('--- phase %s %s rc=%d %s' % (script.split('/')[2], ph, p.returncode, json.dumps(fl)[:900]))
        return fl

    rs = {k: {'failures': [], 'warnings': [], 'complete': False, 'note': ''} for k in ('s1', 's2', 's3', 's4')}
    rs4 = {}
    if 'restart' not in skip:
        for tag, script, ackname, env in (('s1', '/v/stage-1/probes.py', 'acked.jsonl', OLD), ('s2', '/v/stage-2/probes2.py', 'acked2.jsonl', OLD), ('s3', '/v/stage-3/probes3.py', 'acked3.jsonl', OLD3), ('s4', '/v/stage-4/probes4.py', 'acked4.jsonl', None)):
            res = rs[tag]
            f_ = phase(script, 'pre', tag + 'pre', env)
            res['failures'] += f_
            if tag == 's4':
                rs4['pre4'] = {'failures': f_}
            docker('kill', name)
            docker('start', name)
            ok1, dt = wait_healthy(tag + ' after kill+start')
            if dt > 60:
                res['failures'].append('restart: first healthy response after %.1fs > 60 s' % dt)
            f_ = phase(script, 'post', tag + 'post', env)
            res['failures'] += f_
            if tag == 's4':
                rs4['post4'] = {'failures': f_}
            cn = 'pr4-%s-%skillpre' % (rev8, tag)
            docker('rm', '-f', cn)
            args = B + ['--out', '/out', '--phase', 'killpre'] + (['--strip-plain'] if 'stage-1' in script else [])
            envs = []
            if os.environ.get('PROBE_CANDIDATE') == '1':
                envs += ['-e', 'PROBE_CANDIDATE=1']
            for k, v in (env or {}).items():
                envs += ['-e', '%s=%s' % (k, v)]
            docker(*(['run', '-d', '--name', cn, '--network', 'container:' + name, '-v', probes + ':/v:ro', '-v', out + ':/out'] + envs + [PYIMG, 'python', '-I', script, *args]))
            ack = os.path.join(out, ackname)
            for _ in range(120):
                if os.path.exists(ack) and os.path.getsize(ack) > 2000:
                    break
                time.sleep(0.5)
            time.sleep(1.5)
            docker('kill', name)
            docker('wait', cn, timeout=120)
            docker('rm', '-f', cn)
            docker('start', name)
            ok2, dt = wait_healthy(tag + ' after mid-traffic kill')
            if dt > 60:
                res['failures'].append('restart after mid-traffic kill: first healthy response %.1fs' % dt)
            f_ = phase(script, 'killpost', tag + 'killpost', env)
            res['failures'] += f_
            if tag == 's4':
                rs4['killpost4'] = {'failures': f_}
            if tag == 's4':
                rs4['killpre4'] = {'failures': []}
            res['complete'] = True
        alive('restart phases')
    for k in rs:
        json.dump(rs[k], open(os.path.join(out, 'restart%s.json' % k[1]), 'w'))
    json.dump(rs4, open(os.path.join(out, 'restart4.json'), 'w'))

    # ---- stage-1 rows against stage-4
    if 's1rows' not in skip:
        t = time.time()
        p = probe_container('/v/stage-1/probes.py', B + ['--out', '/out', '--strip-plain', '--folder', '/svc', '--heavy-result', '/out/heavy1.json', '--phase-result', '/out/restart1.json', '--json', '/out/rows1.json'], 's1rows', timeout=3000, env=OLD)
        say('--- stage-1 probes against stage-4 (%.0fs) rc=%d\n%s%s' % (time.time() - t, p.returncode, p.stdout[-9000:], p.stderr[-600:]))
        open(os.path.join(base, 'probes1.out.txt'), 'w', encoding='utf-8').write(p.stdout + p.stderr)

    # ---- upgrade path: accepted stage-2 and stage-1 images drive, stage-3 imports
    upg = {'complete': True, 'rows': []}
    if 'upgrade' not in skip:
        def ensure_image(img_, rev_, folder_):
            if docker('image', 'inspect', img_).returncode:
                say('building the accepted image %s from the repository' % img_)
                tmp = os.path.join(base, 'src-' + rev_[:8])
                sh(['git', 'clone', '--quiet', a.repo, tmp], check=True)
                sh(['git', '-C', tmp, 'checkout', '--quiet', rev_], check=True)
                pb = docker('build', '-t', img_, os.path.join(tmp, folder_), timeout=1800)
                say('image build rc=%d' % pb.returncode)
        ensure_image(S1_IMG, S1_REV, 'stage-1')
        ensure_image(S2_IMG, S2_REV, 'stage-2')
        for src, img_ in (('s2', S2_IMG), ('s1', S1_IMG)):
            n1 = '%s-for-upgrade-%s' % (src, rev8)
            docker('rm', '-f', n1)
            docker('run', '-d', '--name', n1, '--cpus', '2', '--memory', '3g', '--network', 'none', '-e', 'PORT=%d' % PORT, img_)
            wait_healthy('%s image for upgrade' % src, target=n1)
            p = probe_container('/v/stage-3/upgrade3.py', ['--phase', 'drive', '--from', src] + B + ['--dir', '/out'], 'updrive' + src, target=n1, timeout=900)
            say('--- upgrade drive from %s rc=%d %s %s' % (src, p.returncode, p.stdout.strip()[-500:], p.stderr.strip()[-300:]))
            docker('rm', '-f', n1)
            p = probe_container('/v/stage-3/upgrade3.py', ['--phase', 'check', '--from', src] + B + ['--dir', '/out'], 'upcheck' + src, timeout=900, env=OLD3)
            say('--- upgrade check from %s rc=%d\n%s %s' % (src, p.returncode, p.stdout.strip()[-2500:], p.stderr.strip()[-300:]))
            fn = os.path.join(out, 'upgrade-%s.json' % src)
            if os.path.exists(fn):
                j = json.load(open(fn))
                for r in j['rows']:
                    upg['rows'].append({'row': r['row'], 'status': r['status'], 'failures': ['[from %s] %s' % (src, x) for x in r['failures']]})
            else:
                upg['complete'] = False
                for row in ('S3-20', 'S3-21', 'S3-22', 'S3-23'):
                    upg['rows'].append({'row': row, 'status': 'FAIL', 'failures': ['[from %s] upgrade check produced no result: %s' % (src, (p.stdout + p.stderr)[-300:])]})
        merged = {}
        for r in upg['rows']:
            x = merged.setdefault(r['row'], {'row': r['row'], 'status': 'PASS', 'failures': []})
            if r['status'] != 'PASS':
                x['status'] = 'FAIL'
            x['failures'] += r['failures']
        upg['rows'] = [merged[k] for k in sorted(merged)]
    else:
        upg['complete'] = False
    json.dump(upg, open(os.path.join(out, 'upgrade.json'), 'w'), indent=1)
    # accepted stage-3 image drives, stage-4 imports its export (S4-30..S4-32)
    if 'upgrade' not in skip:
        if docker('image', 'inspect', S3_IMG).returncode:
            say('building the accepted image %s from the repository' % S3_IMG)
            tmp = os.path.join(base, 'src-' + S3_REV[:8])
            sh(['git', 'clone', '--quiet', a.repo, tmp], check=True)
            sh(['git', '-C', tmp, 'checkout', '--quiet', S3_REV], check=True)
            say('image build rc=%d' % docker('build', '-t', S3_IMG, os.path.join(tmp, 'stage-3'), timeout=1800).returncode)
        n1 = 's3-for-upgrade-' + rev8
        docker('rm', '-f', n1)
        docker('run', '-d', '--name', n1, '--cpus', '2', '--memory', '3g', '--network', 'none', '-e', 'PORT=%d' % PORT, S3_IMG)
        wait_healthy('s3 image for upgrade', target=n1)
        p = probe_container('/v/stage-4/upgrade4.py', ['--phase', 'drive'] + B + ['--dir', '/out'], 'updrives3', target=n1, timeout=900)
        say('--- upgrade drive from s3 rc=%d %s %s' % (p.returncode, p.stdout.strip()[-500:], p.stderr.strip()[-300:]))
        docker('rm', '-f', n1)
        p = probe_container('/v/stage-4/upgrade4.py', ['--phase', 'check'] + B + ['--dir', '/out'], 'upchecks3', timeout=900)
        say('--- upgrade check from s3 rc=%d\n%s %s' % (p.returncode, p.stdout.strip()[-2500:], p.stderr.strip()[-300:]))

    # ---- dashboard + published port (bridge network, outbound allowed only because the browser needs a reachable port)
    docker('rm', '-f', name + '-br')
    p = docker('run', '-d', '--name', name + '-br', '--cpus', '2', '--memory', '3g', '-p', '127.0.0.1:0:%d' % PORT, '-e', 'PORT=%d' % PORT, img)
    port = None
    if p.returncode == 0:
        for _ in range(120):
            pp = docker('port', name + '-br', str(PORT))
            mt = re.search(r':(\d+)\s*$', pp.stdout.strip().splitlines()[0]) if pp.stdout.strip() else None
            if mt:
                import urllib.request
                try:
                    with urllib.request.urlopen('http://127.0.0.1:%s/health' % mt.group(1), timeout=2) as r:
                        if r.status == 200:
                            port = mt.group(1)
                            break
                except Exception:
                    pass
            time.sleep(0.5)
    say('--- published-port health check:', 'OK port %s' % port if port else 'FAILED')
    if not port:
        block('GET /health through a published port mapping did not return 200')
    elif 'dash' not in skip:
        t = time.time()
        p = sh([sys.executable, os.path.join(probes, 'stage-2', 'dash2.py'), '--base', 'http://127.0.0.1:%s' % port, '--out', out, '--folder', folder], timeout=900)
        say('--- dashboard (%.0fs) rc=%d\n%s%s' % (time.time() - t, p.returncode, p.stdout[-3000:], p.stderr[-800:]))
        shots = os.path.join(out, 'shots')
        if os.path.isdir(shots):
            say('screenshots:', ', '.join(sorted(os.listdir(shots))))
    docker('rm', '-f', name + '-br')

    # ---- stage-2 rows against stage-4 (S2-27..29 are replaced by the stage-3 upgrade rows)
    if 's2rows' not in skip:
        t = time.time()
        p = probe_container('/v/stage-2/probes2.py', B + ['--out', '/out', '--rows', S2_ROWS, '--folder', '/svc', '--heavy-result', '/out/heavy2.json', '--phase-result', '/out/restart2.json',
                                                         '--s1-result', '/out/rows1.json', '--upgrade-result', '/out/upgrade.json', '--dash-result', '/out/dash.json', '--json', '/out/rows2.json'], 's2rows', timeout=3000, env=OLD2)
        say('--- stage-2 probes against stage-4 (%.0fs) rc=%d\n%s%s' % (time.time() - t, p.returncode, p.stdout[-9000:], p.stderr[-800:]))
        open(os.path.join(base, 'probes2.out.txt'), 'w', encoding='utf-8').write(p.stdout + p.stderr)

    # ---- stage-3 rows
    args = ['--folder', '/svc', '--s0-result', '/out/s0.json', '--s1-result', '/out/rows1.json', '--s2-result', '/out/rows2.json', '--heavy-result', '/out/heavy3.json',
            '--phase-result', '/out/restart3.json', '--upgrade-result', '/out/upgrade.json', '--dash-result', '/out/dash.json', '--json', '/out/rows3.json']
    if a.s3_rows:
        args += ['--rows', a.s3_rows]
    t = time.time()
    p = probe_container('/v/stage-3/probes3.py', B + ['--out', '/out'] + args, 's3rows', timeout=3000, env=OLD3)
    say('--- stage-3 probes (%.0fs) rc=%d\n%s%s' % (time.time() - t, p.returncode, p.stdout[-14000:], p.stderr[-800:]))
    open(os.path.join(base, 'probes3.out.txt'), 'w', encoding='utf-8').write(p.stdout + p.stderr)
    # ---- stage-4 rows, every result file
    args = ['--folder', '/svc', '--s0-result', '/out/s0.json', '--s1-result', '/out/rows1.json', '--s2-result', '/out/rows2.json', '--s3-result', '/out/rows3.json',
            '--heavy-result', '/out/heavy4.json', '--phase-result', '/out/restart4.json', '--upgrade-result', '/out/upgrade-s3.json', '--dash-result', '/out/dash.json', '--json', '/out/rows4.json']
    if a.s4_rows:
        args += ['--rows', a.s4_rows]
    t = time.time()
    p = probe_container('/v/stage-4/probes4.py', B + ['--out', '/out'] + args, 's4rows', timeout=3000)
    say('--- stage-4 probes (%.0fs) rc=%d\n%s%s' % (time.time() - t, p.returncode, p.stdout[-14000:], p.stderr[-800:]))
    open(os.path.join(base, 'probes4.out.txt'), 'w', encoding='utf-8').write(p.stdout + p.stderr)
    lg = docker('logs', '--tail', '30', name)
    say('--- service log tail\n' + (lg.stdout + lg.stderr)[-1500:])
    docker('rm', '-f', name)
    return finish(summary, base, say, os.path.join(out, 'rows4.json'), os.path.join(out, 'rows3.json'), os.path.join(out, 'rows2.json'), os.path.join(out, 'rows1.json'))


def finish(summary, base, say, rows=None, rows3=None, rows2=None, rows1=None):
    bad = []
    for fn, key in ((rows, 'rows_not_passing'), (rows3, 'stage3_rows_not_passing'), (rows2, 'stage2_rows_not_passing'), (rows1, 'stage1_rows_not_passing')):
        if fn and os.path.exists(fn):
            rs = json.load(open(fn))
            summary[key] = [r['row'] for r in rs if r['status'] != 'PASS']
            summary[key.replace('not_passing', 'total')] = len(rs)
            bad += summary[key]
        else:
            summary[key] = 'rows did not run'
            bad.append(key)
    say('SUMMARY ' + json.dumps(summary))
    open(os.path.join(base, 'summary.json'), 'w').write(json.dumps(summary, indent=1))
    ok = not summary['blockers'] and rows and not bad
    say('RESULT', 'ALL PROBES PASS' if ok else 'PROBLEMS FOUND (see report) in %s' % base)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
