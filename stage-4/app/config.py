"""Runtime configuration (environment with fixed defaults)."""
import os

PORT = int(os.environ.get("PORT", "8080"))
DATA_DIR = os.environ.get("DATA_DIR", "/var/lib/exposure")

# Planner strategy used by POST /plans. "net" (best net gain first, under rule 3,
# accepted exposures left off) is the default; "reference" is the stage-3 starting
# policy with the same acceptance rule, the fallback of every other strategy, and
# PLANNER_STRATEGY=reference selects it.
DEFAULT_STRATEGY = "net"
STRATEGY = os.environ.get("PLANNER_STRATEGY", DEFAULT_STRATEGY)
