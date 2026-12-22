"""World_4 (supplied) played against the in-process stand-in: checks the verifier's model and stand-in against the supplied world."""
import os, sys, time, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
import lib4
from fakesvc4 import Fake4
sys.dont_write_bytecode = True
sys.path.insert(0, r'C:\bw\starfield-buildathon-2026\challenges\exposure\test')
import world_4 as sim
import lib

class Stub:
    def __init__(self):
        self.fk = Fake4()
        self.n = 0
    def reset(self, body):
        st, j = self.fk.handle('POST', '/_test/reset', body, None, None, False)
    def get(self, path, token, **params):
        from urllib.parse import urlencode
        q = urlencode(params)
        st, j = self.fk.handle('GET', path + ('?' + q if q else ''), None, token, None, False)
        if st != 200:
            raise sim.WorldError('GET %s answered %s: %s' % (path, st, str(j)[:200]))
        return json.loads(json.dumps(j))
    def post(self, path, token, body, key):
        st, j = self.fk.handle('POST', path, json.loads(json.dumps(body)), token, key, False)
        return st, json.loads(json.dumps(j))
    def close(self): pass

seed = int(sys.argv[1]) if len(sys.argv) > 1 else 5
prof = sys.argv[2] if len(sys.argv) > 2 else 'standard'
days = int(sys.argv[3]) if len(sys.argv) > 3 else 28
t0 = time.time()
q = sim.make_quarter(seed, deployments=24, teams=3, packages=14, advisories=50, days=days, profile=prof)
w = sim.World(q, Stub(), stage=4)
try:
    w.play()
    sim.audit(w, days='all')
    print('OK seed', seed, prof, 'loss', w.result.loss, 'secs', round(time.time() - t0, 1))
except sim.WorldError as e:
    print('WORLD ERROR seed', seed, prof, str(e)[:900])
