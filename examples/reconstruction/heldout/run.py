"""Use the external evaluator unchanged on a separate, frozen set."""

import argparse
import importlib.util
import sys
from hashlib import sha256
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
NAMES = ("feedback", "pert", "pressure")
EVALUATOR = HERE.parent / "external" / "evaluate.py"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evaluator", type=Path, default=EVALUATOR)
    parser.add_argument("--check-only", action="store_true")
    parser.add_argument("--scripts", type=Path)
    parser.add_argument("-o", "--out", type=Path)
    args = parser.parse_args()
    if not args.check_only and not (args.scripts and args.out):
        parser.error("Supply --scripts and --out, or use --check-only.")
    for line in (HERE / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        checksum, filename = line.split("  ", 1)
        raw = (HERE / filename).read_bytes()
        if filename.endswith(".json"):
            raw = raw.replace(b"\r\n", b"\n")
        if sha256(raw).hexdigest() != checksum:
            raise ValueError(f"Input changed: {filename}")
    module = importlib.util.spec_from_file_location(
        "external_evaluator", args.evaluator
    )
    evaluator = importlib.util.module_from_spec(module)
    module.loader.exec_module(evaluator)
    evaluator.HERE = HERE
    for name in NAMES:
        source, spec, mask = evaluator.load_case(name)
        with Image.open(source) as image:
            w, h = image.size
            if image.mode != "RGB" or mask.shape != (h, w):
                raise ValueError(f"Invalid raster or mask dimensions in {name}")
            if set(np.unique(mask)) != set(range(len(spec["targets"]) + 1)):
                raise ValueError(f"Invalid mask indices in {name}")
            for index, target in enumerate(spec["targets"], 1):
                x, y = target["point"]
                if not (0 <= x < w and 0 <= y < h and mask[y, x] == index):
                    raise ValueError(f"Invalid click in {name}: {target}")
                if image.getpixel((x, y)) == (255, 255, 255):
                    raise ValueError(f"Click on paper in {name}: {target}")
                if "arrow" in target:
                    x, y, u, v = target["arrow"]
                    if not (0 <= x < w and 0 <= u < w and 0 <= y < h and 0 <= v < h):
                        raise ValueError(f"Invalid arrow in {name}: {target}")
            for label in spec["labels"]:
                x, y, u, v = label["box"]
                if not (label["text"] and 0 <= x < u <= w and 0 <= y < v <= h):
                    raise ValueError(f"Invalid label in {name}: {label}")
    if args.check_only:
        print("Verified all three case files, masks and annotations.")
        return
    if not (args.scripts / "reconstruction" / "__init__.py").is_file():
        parser.error("Choose a scripts directory containing reconstruction.")
    sys.path.insert(0, str(args.scripts.resolve()))
    evaluator.run(args.out, NAMES)


if __name__ == "__main__":
    main()
