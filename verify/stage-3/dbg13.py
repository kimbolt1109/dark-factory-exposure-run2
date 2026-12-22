"""Re-run one random world of S3-13 against a service; print the full difference of a plan from the starting policy.
python dbg13.py --base URL SEED  (host Python)"""
import sys, os, json
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
base = sys.argv[sys.argv.index('--base') + 1]; seed = int(sys.argv[-1])
sys.argv = [sys.argv[0], '--base', base]
import probes3 as P
import scn3, lib
lib.svc = lib.Svc(base)
lib3 = P.lib3 if hasattr(P, 'lib3') else __import__('lib3')
P.run_random3(seed, steps=34, past_checks=False, exact=True)
for e in P.ERR:
    print(e[:3000])
    print('---')
print('errors', len(P.ERR))
