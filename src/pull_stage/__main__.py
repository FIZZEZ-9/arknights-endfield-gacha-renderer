"""Render a local JSON list of ten cards."""

import argparse
import json
from pathlib import Path

from .render import CARD_COUNT, Card, Renderer


def load_cards(manifest: Path) -> list[Card]:
    entries = json.loads(manifest.read_text(encoding="utf-8-sig"))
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
    return cards


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("-o", "--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, help="Nonnegative floor seed")
    parser.add_argument("--gpu", action="store_true", help="Try EGL and fall back to CPU")
    parser.add_argument("--cache-dir", type=Path)
    args = parser.parse_args()
    try:
        cards = load_cards(args.manifest)
        if args.output.suffix.lower() != ".png":
            raise ValueError("Output path must end with .png")
        if any(args.output.resolve() == card.art.resolve() for card in cards):
            raise ValueError("Output must be different from input artwork")
        with Renderer(cache_dir=args.cache_dir, gpu=args.gpu) as renderer:
            data = renderer.png(cards, floor_seed=args.seed)
        args.output.write_bytes(data)
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
