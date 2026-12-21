"""variant_run.py <strategy> <seed> ... -> loss per seed in the in-memory model (default size)."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import play
from variants import VariantService

strategy = sys.argv[1]
for s in sys.argv[2:]:
    service = VariantService(strategy)
    service.times, service.plans = [], None
    r = play.play(service, play.make(int(s), "default"))
    print(json.dumps({"strategy": strategy, "seed": int(s), "loss": r["loss"],
                      "audit": r["audit"], "broke": r["broke"]}), flush=True)
