"""Static checks of a stage folder (row 9, row 11 licence listing). Returns a list of problem strings."""
import os
import re
import sys

SECRET = [
    (re.compile(r'-----BEGIN [A-Z ]*PRIVATE KEY-----'), 'private key block'),
    (re.compile(r'AKIA[0-9A-Z]{16}'), 'cloud access key id shape'),
    (re.compile(r'ghp_[A-Za-z0-9]{20,}'), 'github token shape'),
    (re.compile(r'sk-[A-Za-z0-9]{20,}'), 'api key shape'),
    (re.compile(r'(?i)(password|secret|api[_-]?key|auth[_-]?token)\s*[:=]\s*["\'][A-Za-z0-9+/_\-]{12,}["\']'), 'assigned secret literal'),
]


def files(folder):
    for root, dirs, fs in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in ('.git', 'node_modules', '__pycache__', '.venv')]
        for f in fs:
            yield os.path.join(root, f)


def check(folder):
    out = []
    names = {os.path.relpath(p, folder).replace('\\', '/') for p in files(folder)}
    if 'Dockerfile' not in names:
        out.append('no Dockerfile in the service folder')
    if 'RUN.md' not in names:
        out.append('no RUN.md in the service folder')
    for bad in ('CLAUDE.md', 'AGENTS.md', 'GEMINI.md', '.cursorrules'):
        if any(n.endswith(bad) for n in names):
            out.append('agent instruction file in service folder: ' + bad)
    run = os.path.join(folder, 'RUN.md')
    if os.path.exists(run):
        t = open(run, encoding='utf-8', errors='replace').read()
        if 'docker build' not in t:
            out.append('RUN.md has no docker build command')
        if 'docker run' not in t:
            out.append('RUN.md has no docker run command')
        if 'PORT' not in t:
            out.append('RUN.md does not mention PORT')
    df = os.path.join(folder, 'Dockerfile')
    if os.path.exists(df):
        t = open(df, encoding='utf-8', errors='replace').read()
        if not re.search(r'(?im)^\s*FROM\s+\S+', t):
            out.append('Dockerfile has no FROM')
        if re.search(r'(?i)(curl|wget|pip install|npm install|go mod download|apt-get install)', t) is None:
            pass
    for p in files(folder):
        try:
            if os.path.getsize(p) > 2_000_000:
                continue
            t = open(p, encoding='utf-8', errors='ignore').read()
        except OSError:
            continue
        for rx, what in SECRET:
            if rx.search(t):
                out.append('%s in %s' % (what, os.path.relpath(p, folder)))
    return out


def deps(folder):
    """Dependency declarations for the licence review (printed, judged by hand)."""
    res = []
    for p in files(folder):
        b = os.path.basename(p)
        if b in ('requirements.txt', 'pyproject.toml', 'package.json', 'go.mod', 'Cargo.toml', 'pom.xml', 'build.gradle') or b.startswith('requirements'):
            res.append((os.path.relpath(p, folder), open(p, encoding='utf-8', errors='ignore').read()[:2000]))
    return res


if __name__ == '__main__':
    probs = check(sys.argv[1])
    for p in probs:
        print('PROBLEM', p)
    for n, t in deps(sys.argv[1]):
        print('DEPFILE', n)
        print(t)
    sys.exit(1 if probs else 0)
