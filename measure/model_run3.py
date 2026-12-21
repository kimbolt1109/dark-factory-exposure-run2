"""model_run3.py <strategy> <profile> <seed> ... : stage 3 quarters in the in-memory model."""
import json, os, sys
os.environ["EXPOSURE_STAGE"] = "3"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import play
from variants3 import service_for

strategy, profile = sys.argv[1], sys.argv[2]
for s in sys.argv[3:]:
    service = service_for(strategy)
    r = play.play(service, play.make(int(s), profile))
    print(json.dumps({"strategy": strategy, "profile": profile, "seed": int(s),
                      "loss": r["loss"], "audit": r["audit"], "broke": r["broke"],
                      "plans": play.digest(service.plans_made)}), flush=True)
