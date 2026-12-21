"""Run a stage-3 verifier script against the in-process stand-in (debugging the probes only).  python fakerun.py SCRIPT [args...]"""
import itertools, os, runpy, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
src = open(os.path.join(HERE, 'fakesvc.py'), encoding='utf-8').read().replace("\nmain()\n", "\n")
g = {'__name__': 'fakesvc', '__file__': os.path.join(HERE, 'fakesvc.py')}
exec(compile(src, 'fakesvc.py', 'exec'), g)
import lib
fk = g['Fake']()
fk.n = itertools.count(1)
class Svc:
    maxlat = 0
    def call(self, *x, **k):
        return fk.call(*x, **k)
lib.Svc = lambda base: Svc()
script = sys.argv[1]
sys.argv = [script, '--base', 'http://x'] + sys.argv[2:]
runpy.run_path(os.path.join(HERE, script), run_name='__main__')
