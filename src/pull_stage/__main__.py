"""Render a local ten-pull JSON manifest or create an editable starter folder."""

import argparse
import json
from pathlib import Path

from .render import CARD_COUNT, Card, Renderer


def load_manifest(manifest: Path):
    entries = json.loads(manifest.read_text(encoding="utf-8-sig"))
    options = {}
    if isinstance(entries, dict):
        options = entries.copy()
        entries = options.pop("cards", None)
        unknown = options.keys() - {"resolution", "scale", "microtext"}
        if unknown:
            raise ValueError(f"Unknown settings: {', '.join(sorted(unknown))}")
    if not isinstance(entries, list) or len(entries) != CARD_COUNT:
        raise ValueError("Expected a JSON array of exactly 10 cards")
    cards = []
    for number, entry in enumerate(entries, 1):
        try:
            if not isinstance(entry, dict) or not isinstance(entry.get("art"), str):
                raise ValueError("Expected an object with an art path")
            cards.append(Card(**{**entry, "art": manifest.parent / entry["art"]}))
        except (TypeError, ValueError) as error:
            raise ValueError(f"Card {number}: {error}") from error
    return cards, options


def load_cards(manifest: Path) -> list[Card]:
    return load_manifest(manifest)[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("manifest", type=Path, nargs="?")
    source.add_argument("--init", type=Path, metavar="DIR", help="Create a new example with ten editable images")
    parser.add_argument("-o", "--output", type=Path, help="Output PNG (defaults to result.png beside the manifest)")
    parser.add_argument("--seed", type=int, help="Nonnegative floor seed")
    parser.add_argument("--gpu", action="store_true", help="Try EGL and fall back to CPU")
    parser.add_argument("--cache-dir", type=Path)
    parser.add_argument("--assets", type=Path, help="Local star, badge and font overrides")
    parser.add_argument("--microtext", help=r"Two lines separated by \n, with optional {index} and {rarity}")
    size = parser.add_mutually_exclusive_group()
    size.add_argument("--resolution", "--width", help="1k, 2k, 3k, 4k or a width in pixels")
    size.add_argument("--scale", type=float, help="Multiplier relative to 1920 px wide")
    args = parser.parse_args()
    try:
        if args.init is not None:
            from .demo import generate
            args.manifest = generate(args.init)
        cards, options = load_manifest(args.manifest)
        output = args.output or args.manifest.with_name("result.png")
        if output.suffix.lower() != ".png":
            raise ValueError("Output path must end with .png")
        if any(output.resolve() == card.art.resolve() for card in cards):
            raise ValueError("Output must be different from input artwork")
        assets = args.assets
        default_assets = args.manifest.parent / "assets"
        if assets is None and default_assets.is_dir():
            assets = default_assets
        if assets and output.resolve().parent == assets.resolve():
            raise ValueError("Choose an output outside the assets directory")
        if args.resolution is not None or args.scale is not None:
            options.update(resolution=args.resolution, scale=args.scale)
        if args.microtext is not None:
            options["microtext"] = args.microtext.replace("\\n", "\n")
        with Renderer(cache_dir=args.cache_dir, gpu=args.gpu, assets_dir=assets, **options) as renderer:
            data = renderer.png(cards, floor_seed=args.seed)
        output.write_bytes(data)
        print(f"Saved {output} ({renderer.width}px wide)")
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
