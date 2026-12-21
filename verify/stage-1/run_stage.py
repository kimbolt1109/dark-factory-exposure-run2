"""Orchestrates one verification of a stage-1 revision on this machine (one docker run at a time).

python run_stage.py --rev <full 40-hex hash> [--repo C:\\bw\\result] [--work C:\\bw\\verify-work] [--probes DIR] [--skip-heavy]

Steps: fresh clone at the revision -> docker build -> static checks -> start the service (2 CPUs, 3 GiB,
no network, -e PORT) -> time to first healthy response -> heavy volume runs (typical, adversarial)
-> restart/kill phases -> every probe row -> bridge-network bind check.
The probes run in a python:3.12-slim container that shares the service container's network namespace.
Writes everything to <work>/<rev8>/ and prints a summary. Nothing here touches stage-1 sources.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time

PORT = 8080
PYIMG = 'python:3.12-slim'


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
    ap.add_argument('--probes', default=os.path.dirname(os.path.abspath(__file__)))
    ap.add_argument('--skip-heavy', action='store_true')
    ap.add_argument('--rows')
    ap.add_argument('--keep', action='store_true')
    ap.add_argument('--strategy', default='')
    ap.add_argument('--candidate-probes', action='store_true', help='probes in candidate mode without setting the environment variable (default is the candidate)')
    a = ap.parse_args()
    if not re.fullmatch(r'[0-9a-f]{40}', a.rev):
        sys.exit('--rev must be the full 40-hex revision hash')
    rev8 = a.rev[:8]
    base = os.path.join(a.work, rev8 + '-' + time.strftime('%H%M%S'))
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

    # 1. fresh clone at the revision
    sh(['git', 'clone', '--quiet', a.repo, clone], check=True)
    sh(['git', '-C', clone, 'checkout', '--quiet', a.rev], check=True)
    head = sh(['git', '-C', clone, 'rev-parse', 'HEAD']).stdout.strip()
    say('clone HEAD', head)
    if head != a.rev:
        block('revision in the clone is %s, not %s' % (head, a.rev))
        return finish(summary, base, say)
    folder = os.path.join(clone, 'stage-1')
    if not os.path.isdir(folder):
        block('no stage-1 folder at this revision')
        return finish(summary, base, say)
    probes = a.probes
    # 2. static checks
    p = sh([sys.executable, '-I', os.path.join(probes, 'static.py'), folder])
    say('--- static\n' + p.stdout.strip())
    if p.returncode:
        block('static check: ' + p.stdout.strip()[:500])
    # 3. build (outbound network available at build)
    img = 'exposure-s1:' + rev8
    t0 = time.time()
    p = docker('build', '-t', img, folder, timeout=1500)
    say('--- docker build %.0fs rc=%d\n%s' % (time.time() - t0, p.returncode, (p.stdout + p.stderr)[-1200:]))
    if p.returncode:
        block('docker build failed')
        return finish(summary, base, say)
    name = 's1-' + rev8
    docker('rm', '-f', name)
    # 4. start
    t_start = time.time()
    p = docker(*(['run', '-d', '--name', name, '--cpus', '2', '--memory', '3g', '--network', 'none', '-e', 'PORT=%d' % PORT] + (['-e', 'PLANNER_STRATEGY=' + a.strategy] if a.strategy else []) + [img]))
    if p.returncode:
        block('docker run failed: ' + (p.stdout + p.stderr)[-400:])
        return finish(summary, base, say)

    def probe_container(args, label, timeout=3000, detach=False):
        label = re.sub(r'[^A-Za-z0-9]', '', label)
        cmd = ['run'] + (['-d'] if detach else ['--rm']) + ['--name', 'pr-%s-%s' % (rev8, label), '--network', 'container:' + name,
               '-v', probes + ':/p:ro', '-v', out + ':/out', '-v', folder + ':/svc:ro', PYIMG, 'python', '-I', '/p/probes.py',
               '--base', 'http://127.0.0.1:%d' % PORT, '--out', '/out'] + args
        docker('rm', '-f', 'pr-%s-%s' % (rev8, label))
        return docker(*cmd, timeout=timeout)

    def heavy(profile):
        docker('rm', '-f', 'hv-%s' % rev8)
        cmd = ['run', '--rm', '--name', 'hv-%s' % rev8, '--network', 'container:' + name, '-v', probes + ':/p:ro', '-v', out + ':/out', PYIMG,
               'python', '-I', '/p/heavy.py', '--base', 'http://127.0.0.1:%d' % PORT, '--profile', profile, '--out', '/out/heavy-%s.json' % profile] + (['--candidate'] if (a.strategy or a.candidate_probes) else [])
        return docker(*cmd, timeout=3600)

    def wait_healthy(label):
        t = time.time()
        p = probe_container(['--phase', 'wait'], 'w' + label, timeout=200)
        dt = time.time() - t
        say('--- %s: wait for first healthy response: %.1fs (includes container start) rc=%d %s %s' % (label, dt, p.returncode, p.stdout.strip()[-200:], p.stderr.strip()[-300:]))
        return p.returncode == 0, dt

    healthy, dt = wait_healthy('initial start')
    summary['first_health_secs'] = round(time.time() - t_start, 1)
    if not healthy:
        block('no healthy response after start; logs: ' + docker('logs', '--tail', '40', name).stdout[-600:] + docker('logs', '--tail', '40', name).stderr[-600:])
        return finish(summary, base, say)
    if time.time() - t_start > 60:
        block('start to first healthy response %.1fs > 60 s' % (time.time() - t_start))

    # 5. heavy volume
    heavy_res = {'complete': True, 'failures': [], 'warnings': []}
    if not a.skip_heavy:
        for prof in ('typical', 'adversarial'):
            t = time.time()
            p = heavy(prof)
            say('--- heavy %s (%.0fs) rc=%d\n%s' % (prof, time.time() - t, p.returncode, p.stdout[-3500:] + p.stderr[-500:]))
            fn = os.path.join(out, 'heavy-%s.json' % prof)
            if os.path.exists(fn):
                r = json.load(open(fn))
                heavy_res['complete'] = heavy_res['complete'] and r['complete']
                heavy_res['failures'] += ['[%s] %s' % (prof, x) for x in r['failures']]
                heavy_res['warnings'] += ['[%s] %s' % (prof, x) for x in r['warnings']]
            else:
                heavy_res['complete'] = False
                heavy_res['failures'].append('[%s] heavy run produced no result (rc=%d): %s' % (prof, p.returncode, (p.stdout + p.stderr)[-300:]))
            st = docker('stats', '--no-stream', '--format', '{{.MemUsage}} / cpu {{.CPUPerc}}', name)
            say('docker stats after %s: %s' % (prof, st.stdout.strip()))
            oom = docker('inspect', '--format', '{{.State.OOMKilled}} running={{.State.Running}}', name).stdout.strip()
            say('state after %s: OOMKilled=%s' % (prof, oom))
            if not oom.endswith('running=true') or oom.startswith('true'):
                block('service container died or was OOM-killed during the %s run' % prof)
                break
    json.dump(heavy_res, open(os.path.join(out, 'heavy.json'), 'w'))

    # 6. restart / kill phases
    rs = {'failures': [], 'warnings': [], 'complete': False, 'note': ''}

    def phase(ph, label):
        p = probe_container(['--phase', ph], label, timeout=900)
        try:
            j = json.loads(p.stdout.strip().splitlines()[-1])
            fl = j.get('failures', [])
        except Exception:
            fl = ['phase %s printed no result: %s' % (ph, (p.stdout + p.stderr)[-300:])]
        say('--- phase %s rc=%d %s' % (ph, p.returncode, json.dumps(fl)[:900]))
        return fl
    rs['failures'] += phase('pre', 'pre')
    t = time.time()
    docker('kill', name)  # SIGKILL: the process gets no chance to shut down
    docker('start', name)
    ok1, dt = wait_healthy('after kill+start')
    if dt > 60:
        rs['failures'].append('restart: first healthy response after %.1fs > 60 s' % dt)
    rs['failures'] += phase('post', 'post')
    # kill in the middle of heavy traffic
    kp = probe_container(['--phase', 'killpre'], 'killpre', detach=True)
    time.sleep(3.0)
    docker('kill', name)
    docker('wait', 'pr-%s-killpre' % rev8, timeout=120)
    ko = docker('logs', 'pr-%s-killpre' % rev8)
    docker('rm', '-f', 'pr-%s-killpre' % rev8)
    docker('start', name)
    ok2, dt = wait_healthy('after mid-traffic kill')
    if dt > 60:
        rs['failures'].append('restart after mid-traffic kill: first healthy response %.1fs' % dt)
    rs['failures'] += phase('killpost', 'killpost')
    rs['complete'] = True
    json.dump(rs, open(os.path.join(out, 'restart.json'), 'w'))
    say('--- restart phases failures: %d' % len(rs['failures']))

    # 7. all rows
    args = (['--candidate'] if (a.strategy or a.candidate_probes) else []) + ['--folder', '/svc', '--heavy-result', '/out/heavy.json', '--phase-result', '/out/restart.json', '--json', '/out/rows.json']
    if a.rows:
        args += ['--rows', a.rows]
    t = time.time()
    p = probe_container(args, 'rows', timeout=3000)
    say('--- probes (%.0fs) rc=%d\n%s%s' % (time.time() - t, p.returncode, p.stdout[-12000:], p.stderr[-800:]))
    open(os.path.join(base, 'probes.out.txt'), 'w', encoding='utf-8').write(p.stdout + p.stderr)
    # 8. container log tail (errors)
    lg = docker('logs', '--tail', '30', name)
    say('--- service log tail\n' + (lg.stdout + lg.stderr)[-1500:])
    docker('rm', '-f', name)
    # 9. bridge network: the service must listen on all interfaces for the port mapping
    docker('rm', '-f', name + '-br')
    p = docker('run', '-d', '--name', name + '-br', '-p', '127.0.0.1:0:%d' % PORT, '-e', 'PORT=%d' % PORT, img)
    if p.returncode == 0:
        time.sleep(1)
        ok_ = False
        for _ in range(100):
            pp = docker('port', name + '-br', str(PORT))
            mt = re.search(r':(\d+)\s*$', pp.stdout.strip().splitlines()[0]) if pp.stdout.strip() else None
            if mt:
                import urllib.request
                try:
                    with urllib.request.urlopen('http://127.0.0.1:%s/health' % mt.group(1), timeout=2) as r:
                        ok_ = r.status == 200
                        if ok_:
                            break
                except Exception:
                    pass
            time.sleep(0.5)
        say('--- published-port health check:', 'OK' if ok_ else 'FAILED')
        if not ok_:
            block('GET /health through a published port mapping did not return 200 (service may bind 127.0.0.1 only)')
        docker('rm', '-f', name + '-br')
    return finish(summary, base, say, os.path.join(out, 'rows.json'))


def finish(summary, base, say, rows=None):
    bad = []
    if rows and os.path.exists(rows):
        for r in json.load(open(rows)):
            if r['status'] != 'PASS':
                bad.append(r['row'])
        summary['rows_not_passing'] = bad
        summary['rows_total'] = len(json.load(open(rows)))
    else:
        summary['rows_not_passing'] = 'rows did not run'
    say('SUMMARY ' + json.dumps(summary))
    open(os.path.join(base, 'summary.json'), 'w').write(json.dumps(summary, indent=1))
    ok = not summary['blockers'] and rows and not bad
    say('RESULT', 'ALL PROBES PASS' if ok else 'PROBLEMS FOUND (see report) in %s' % base)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
