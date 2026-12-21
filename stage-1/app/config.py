"""Runtime configuration (environment with fixed defaults)."""
import os

PORT = int(os.environ.get("PORT", "8080"))
DATA_DIR = os.environ.get("DATA_DIR", "/var/lib/exposure")

# Planner strategy used by POST /plans. "reference" is the section 14 policy and
# is also the fallback of every other strategy.
DEFAULT_STRATEGY = "reference"
STRATEGY = os.environ.get("PLANNER_STRATEGY", DEFAULT_STRATEGY)
