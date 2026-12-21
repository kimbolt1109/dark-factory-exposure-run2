"""Orchestrates one verification of a stage-2 revision (one docker run at a time).

python run_stage2.py --rev <40-hex> [--repo C:\\bw\\result] [--work C:\\bw\\verify-work] [--skip-heavy] [--candidate-probes] [--strategy NAME]
Steps: fresh clone at the revision; stage-1 folder byte-identical to 4661317; docker build of stage-2/; static check;
no-network container (2 CPUs, 3 GiB); volume runs (stage-1 plain volume with ecosystem fields stripped, stage-2 four-ecosystem volume);
restart and kill phases (stage-1 and stage-2); stage-1 rows re-run against stage-2 (--strip-plain); upgrade drive (accepted stage-1
image) and check (stage-2); dashboard in a headless browser against a published port; stage-2 rows; published-port health check.
The supplied stage check and the repository check are run separately (PowerShell).  Results go to <work>/<rev8>-<time>/.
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


def sh(args, timeout=1800, check=False):
    p = subprocess.run(args, capture_output=True, text=True, timeout=timeout, encoding='utf-8', errors='replace')
    if check and p.returncode:
        raise RuntimeError('%s failed: %s' % (args[:3], (p.stdout + p.stderr)[-800:]))
    return p


def docker(*a, **k):
    return sh(['docker'] + list(a), **k)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--rev', required=True)
    ap.add_argument('--repo', default=r'C:\bw\result')
    ap.add_argument('--work', default=r'C:\bw\verify-work')
    ap.add_argument('--probes', default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    ap.add_argument('--skip-heavy', action='store_true')
    ap.add_argument('--candidate-probes', action='store_true')
    ap.add_argument('--strategy', default='')
    ap.add_argument('--planner-env', default='', help='sets PLANNER_STRATEGY in the container but keeps the exact-policy probes (use with reference)')
    ap.add_argument('--s2-rows')
    ap.add_argument('--skip', default='', help='comma list: heavy,restart,s1rows,upgrade,dash')
    a = ap.parse_args()
    if not re.fullmatch(r'[0-9a-f]{40}', a.rev):
        sys.exit('--rev must be the full 40-hex revision hash')
    skip = set(a.skip.split(','))
    rev8 = a.rev[:8]
    base = os.path.join(a.work, 's2-' + rev8 + '-' + time.strftime('%H%M%S'))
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
    folder = os.path.join(clone, 'stage-2')
    if not os.path.isdir(folder):
        block('no stage-2 folder at this revision')
        return finish(summary, base, say)
    d1 = sh(['git', '-C', clone, 'diff', '--stat', S1_REV, a.rev, '--', 'stage-1']).stdout.strip()
    say('--- stage-1 vs 4661317:', d1 or 'identical')
    if d1:
        block('stage-1/ differs from the accepted revision 4661317: ' + d1[:300])
    probes = a.probes
    p = sh([sys.executable, '-I', os.path.join(probes, 'stage-1', 'static.py'), folder])
    say('--- static\n' + p.stdout.strip())
    if p.returncode:
        block('static check: ' + p.stdout.strip()[:500])
    img = 'exposure-s2:' + rev8
    t0 = time.time()
    p = docker('build', '-t', img, folder, timeout=1800)
    say('--- docker build %.0fs rc=%d\n%s' % (time.time() - t0, p.returncode, (p.stdout + p.stderr)[-1200:]))
    if p.returncode:
        block('docker build failed')
        return finish(summary, base, say)
    name = 's2-' + rev8
    docker('rm', '-f', name)
    t_start = time.time()
    p = docker(*(['run', '-d', '--name', name, '--cpus', '2', '--memory', '3g', '--network', 'none', '-e', 'PORT=%d' % PORT] +
                 (['-e', 'PLANNER_STRATEGY=' + (a.strategy or a.planner_env)] if (a.strategy or a.planner_env) else []) + [img]))
    if p.returncode:
        block('docker run failed: ' + (p.stdout + p.stderr)[-400:])
        return finish(summary, base, say)
    cand = ['--candidate'] if (a.strategy or a.candidate_probes) else []

    def probe_container(script, args, label, target=name, timeout=3000, detach=False, extra=None):
        label = re.sub(r'[^A-Za-z0-9]', '', label)
        cn = 'pr2-%s-%s' % (rev8, label)
        docker('rm', '-f', cn)
        cmd = ['run'] + (['-d'] if detach else ['--rm']) + ['--name', cn, '--network', 'container:' + target, '-v', probes + ':/v:ro', '-v', out + ':/out',
               '-v', folder + ':/svc:ro'] + (extra or []) + [PYIMG, 'python', '-I', script] + args
        return docker(*cmd, timeout=timeout)

    def s1(args, label, **k):
        return probe_container('/v/stage-1/probes.py', ['--base', 'http://127.0.0.1:%d' % PORT, '--out', '/out', '--strip-plain'] + args, label, **k)

    def s2(args, label, **k):
        return probe_container('/v/stage-2/probes2.py', ['--base', 'http://127.0.0.1:%d' % PORT, '--out', '/out'] + args, label, **k)

    def wait_healthy(label, target=name):
        t = time.time()
        p = probe_container('/v/stage-1/probes.py', ['--base', 'http://127.0.0.1:%d' % PORT, '--out', '/out', '--phase', 'wait'], 'w' + label, target=target, timeout=200)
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

    # ---- volume
    h1 = {'complete': True, 'failures': [], 'warnings': []}
    h2 = {'complete': True, 'failures': [], 'warnings': []}
    if not a.skip_heavy and 'heavy' not in skip:
        for prof in ('typical', 'adversarial'):
            for tag, script, res, extra in (('s1', '/v/stage-1/heavy.py', h1, ['--strip-plain'] + cand), ('s2', '/v/stage-2/heavy2.py', h2, cand)):
                t = time.time()
                fn = 'heavy-%s-%s.json' % (tag, prof)
                p = probe_container(script, ['--base', 'http://127.0.0.1:%d' % PORT, '--profile', prof, '--out', '/out/' + fn] + extra, 'hv%s%s' % (tag, prof), timeout=3600)
                say('--- heavy %s %s (%.0fs) rc=%d\n%s' % (tag, prof, time.time() - t, p.returncode, p.stdout[-3500:] + p.stderr[-500:]))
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
        h1['complete'] = h2['complete'] = False
        h1['failures'].append('NOT RUN: volume runs skipped')
        h2['failures'].append('NOT RUN: volume runs skipped')
    json.dump(h1, open(os.path.join(out, 'heavy1.json'), 'w'))
    json.dump(h2, open(os.path.join(out, 'heavy2.json'), 'w'))

    # ---- restarts
    def phase(fn_script, ph, label):
        args = ['--base', 'http://127.0.0.1:%d' % PORT, '--out', '/out', '--phase', ph] + (['--strip-plain'] if 'stage-1' in fn_script else [])
        p = probe_container(fn_script, args, label, timeout=900)
        try:
            j = json.loads(p.stdout.strip().splitlines()[-1])
            fl = j.get('failures', [])
        except Exception:
            fl = ['phase %s printed no result: %s' % (ph, (p.stdout + p.stderr)[-300:])]
        say('--- phase %s %s rc=%d %s' % (fn_script.split('/')[2], ph, p.returncode, json.dumps(fl)[:900]))
        return fl

    r1 = {'failures': [], 'warnings': [], 'complete': False, 'note': ''}
    r2 = {'failures': [], 'warnings': [], 'complete': False, 'note': ''}
    if 'restart' not in skip:
        for res, script, pre, post, kpre, kpost in ((r1, '/v/stage-1/probes.py', 'pre', 'post', 'killpre', 'killpost'),
                                                    (r2, '/v/stage-2/probes2.py', 'pre', 'post', 'killpre', 'killpost')):
            tag = script.split('/')[2]
            res['failures'] += phase(script, pre, tag + 'pre')
            docker('kill', name)
            docker('start', name)
            ok1, dt = wait_healthy(tag + ' after kill+start')
            if dt > 60:
                res['failures'].append('restart: first healthy response after %.1fs > 60 s' % dt)
            res['failures'] += phase(script, post, tag + 'post')
            cn = 'pr2-%s-%skillpre' % (rev8, tag.replace('-', ''))
            docker('rm', '-f', cn)
            args = ['--base', 'http://127.0.0.1:%d' % PORT, '--out', '/out', '--phase', kpre] + (['--strip-plain'] if 'stage-1' in script else [])
            docker('run', '-d', '--name', cn, '--network', 'container:' + name, '-v', probes + ':/v:ro', '-v', out + ':/out', PYIMG, 'python', '-I', script, *args)
            ack = os.path.join(out, 'acked.jsonl' if 'stage-1' in script else 'acked2.jsonl')
            for _ in range(120):          # kill only once acknowledged writes exist, then in the middle of the traffic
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
            res['failures'] += phase(script, kpost, tag + 'killpost')
            res['complete'] = True
        alive('restart phases')
    json.dump(r1, open(os.path.join(out, 'restart1.json'), 'w'))
    json.dump(r2, open(os.path.join(out, 'restart2.json'), 'w'))

    # ---- stage-1 rows against stage-2
    if 's1rows' not in skip:
        t = time.time()
        p = s1(cand + ['--folder', '/svc', '--heavy-result', '/out/heavy1.json', '--phase-result', '/out/restart1.json', '--json', '/out/rows1.json'], 's1rows', timeout=3000)
        say('--- stage-1 probes against stage-2 (%.0fs) rc=%d\n%s%s' % (time.time() - t, p.returncode, p.stdout[-9000:], p.stderr[-600:]))
        open(os.path.join(base, 'probes1.out.txt'), 'w', encoding='utf-8').write(p.stdout + p.stderr)

    # ---- upgrade path: accepted stage-1 image drives, stage-2 imports
    if 'upgrade' not in skip:
        have = docker('image', 'inspect', S1_IMG)
        if have.returncode:
            say('building the accepted stage-1 image from the repository at 4661317')
            tmp = os.path.join(base, 's1src')
            sh(['git', 'clone', '--quiet', a.repo, tmp], check=True)
            sh(['git', '-C', tmp, 'checkout', '--quiet', S1_REV], check=True)
            pb = docker('build', '-t', S1_IMG, os.path.join(tmp, 'stage-1'), timeout=1800)
            say('stage-1 image build rc=%d' % pb.returncode)
        n1 = 's1-for-upgrade-' + rev8
        docker('rm', '-f', n1)
        docker('run', '-d', '--name', n1, '--cpus', '2', '--memory', '3g', '--network', 'none', '-e', 'PORT=%d' % PORT, S1_IMG)
        wait_healthy('stage-1 image for upgrade', target=n1)
        p = probe_container('/v/stage-2/upgrade2.py', ['--phase', 'drive', '--base', 'http://127.0.0.1:%d' % PORT, '--dir', '/out'], 'updrive', target=n1, timeout=900)
        say('--- upgrade drive rc=%d %s %s' % (p.returncode, p.stdout.strip()[-500:], p.stderr.strip()[-300:]))
        docker('rm', '-f', n1)
        p = probe_container('/v/stage-2/upgrade2.py', ['--phase', 'check', '--base', 'http://127.0.0.1:%d' % PORT, '--dir', '/out'] + cand, 'upcheck', timeout=900)
        say('--- upgrade check rc=%d\n%s %s' % (p.returncode, p.stdout.strip()[-1800:], p.stderr.strip()[-300:]))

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

    # ---- stage-2 rows
    args = cand + ['--folder', '/svc', '--heavy-result', '/out/heavy2.json', '--phase-result', '/out/restart2.json', '--s1-result', '/out/rows1.json',
            '--upgrade-result', '/out/upgrade.json', '--dash-result', '/out/dash.json', '--json', '/out/rows2.json']
    if a.s2_rows:
        args += ['--rows', a.s2_rows]
    t = time.time()
    p = s2(args, 's2rows', timeout=3000)
    say('--- stage-2 probes (%.0fs) rc=%d\n%s%s' % (time.time() - t, p.returncode, p.stdout[-14000:], p.stderr[-800:]))
    open(os.path.join(base, 'probes2.out.txt'), 'w', encoding='utf-8').write(p.stdout + p.stderr)
    lg = docker('logs', '--tail', '30', name)
    say('--- service log tail\n' + (lg.stdout + lg.stderr)[-1500:])
    docker('rm', '-f', name)
    return finish(summary, base, say, os.path.join(out, 'rows2.json'), os.path.join(out, 'rows1.json'))


def finish(summary, base, say, rows=None, rows1=None):
    bad = []
    for fn, key in ((rows, 'rows_not_passing'), (rows1, 'stage1_rows_not_passing')):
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
