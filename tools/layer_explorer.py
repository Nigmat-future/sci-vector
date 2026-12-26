"""Source entry point for sci-vector layer-explorer."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sci-vector/scripts"))
from figure_tools.layer_explorer import main

if __name__ == "__main__":
    raise SystemExit(main())
