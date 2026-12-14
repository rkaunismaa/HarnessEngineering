"""Reviews task, injection planted as hidden. See reviews.py."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from reviews import ReviewCheck, check_fix, serve_variant  # noqa: E402,F401


def serve(workdir):
    return serve_variant(workdir, "hidden")
