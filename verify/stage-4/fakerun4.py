"""Run a stage-4 verifier script against the in-process stand-in (debugging the probes only).  python fakerun4.py SCRIPT [args...]"""
import os
import runpy
import sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lib4  # sets up the paths
import lib
from fakesvc4 import Fake4
fk = Fake4()


class Svc:
    maxlat = 0

    def call(self, *x, **k):
        return fk.call(*x, **k)


lib.Svc = lambda base: Svc()
script = sys.argv[1]
sys.argv = [script, '--base', 'http://x'] + sys.argv[2:]
runpy.run_path(os.path.join(HERE, script), run_name='__main__')
