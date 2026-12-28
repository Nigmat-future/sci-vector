"""Independent onedir assistant. Accept only local transaction IDs."""

import argparse

from updates.swap import main

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--recover", action="store_true")
    parser.add_argument("ident")
    args = parser.parse_args()
    main(args.ident, args.recover)
