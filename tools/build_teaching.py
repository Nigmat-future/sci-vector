"""Write the native drawing, object dictionary and recipe for each worksheet."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sci-vector/scripts"))

from harness.exports import write_set
from harness.graph import save_scene
from harness.sources import save_json
from studio.content import Topic
from studio.history import fresh_folder
from studio.teaching import STUDIES, build


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with fresh_folder(args.output) as stage:
        for name in STUDIES:
            for language in ("en", "zh", "blank"):
                scene, meta = build(Topic(subject=name, language=language))
                folder = stage / name / language
                write_set(scene, folder)
                save_scene(scene, folder / "graph.json")
                save_json(folder / "teaching.json", meta)


if __name__ == "__main__":
    main()
