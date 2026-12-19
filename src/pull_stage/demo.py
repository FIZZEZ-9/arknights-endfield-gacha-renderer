"""Create an editable ten-pull example using the bundled transparent illustrations."""

from importlib.resources import files
import json
from pathlib import Path

from .customize import DEFAULT_MICROTEXT


# Keep the two repeat draws fixed so the generated example matches the README.
SLOTS = (
    ("GxM", "R"), ("Cxxxxe", "SR"), ("Gxxk", "R"), ("Dxxxxxxk", "SSR"),
    ("Gxxxxi", "SP"), ("Qxxn", "UR"), ("GxM", "R"), ("Kxxi", "SR"),
    ("GxT", "R"), ("Dxxxxxxk", "SSR"),
)


def generate(folder: Path) -> Path:
    """Write independent files for all ten slots without replacing existing files."""
    if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
        raise ValueError(f"Choose an empty folder for --init: {folder}")
    (folder / "art").mkdir(parents=True, exist_ok=True)
    (folder / "assets").mkdir()
    artwork = files("pull_stage").joinpath("sample_art")
    rows = []
    for slot, (name, rarity) in enumerate(SLOTS, 1):
        path = f"art/{slot:02}.png"
        (folder / path).write_bytes(artwork.joinpath(f"{name}.png").read_bytes())
        rows.append(dict(art=path, rarity=rarity, layout="full", is_new=slot in (5, 6)))
    manifest = folder / "cards.json"
    config = dict(resolution="1k", microtext=DEFAULT_MICROTEXT, cards=rows)
    manifest.write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return manifest
