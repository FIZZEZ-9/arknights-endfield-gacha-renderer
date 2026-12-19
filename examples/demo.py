"""Render the bundled transparent illustrations using the Python API."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from pull_stage import Renderer
from pull_stage.__main__ import load_manifest
from pull_stage.demo import generate


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keep", type=Path, help="Save example images and cards.json to an empty folder")
    parser.add_argument("-o", type=Path, default=Path("preview.png"))
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        cards, options = load_manifest(generate(args.keep or Path(tmp)))
        with Renderer(**options) as renderer:
            args.o.write_bytes(renderer.png(cards, floor_seed=42))
