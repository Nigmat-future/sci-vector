"""Source entry point for sci-vector journal-sheet."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sci-vector/scripts"))
from figure_tools.journal_sheet import main

if __name__ == "__main__":
    raise SystemExit(main())
