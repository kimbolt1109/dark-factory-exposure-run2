"""Runtime configuration (environment with fixed defaults)."""
import os

PORT = int(os.environ.get("PORT", "8080"))
DATA_DIR = os.environ.get("DATA_DIR", "/var/lib/exposure")

# Planner strategy used by POST /plans. "reference" is the stage-3 starting policy
# and is also the fallback of every other strategy; PLANNER_STRATEGY=reference
# selects it; it is the default of stage 4. "net" (best net gain first, under rule 3) is selectable.
DEFAULT_STRATEGY = "reference"
STRATEGY = os.environ.get("PLANNER_STRATEGY", DEFAULT_STRATEGY)
