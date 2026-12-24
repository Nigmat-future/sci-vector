"""Expose the skill's import root to both isolated and whole-suite pytest runs."""

import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "sci-vector" / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
