"""Source entry point for sci-vector colour-proof."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sci-vector/scripts"))
from figure_tools.colour_proof import main

if __name__ == "__main__":
    raise SystemExit(main())
