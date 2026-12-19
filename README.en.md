# Arknights Endfield Gacha Renderer

[简体中文](README.md) · **English**

Turn ten local illustrations into a single PNG in the style of the **Arknights: Endfield** recruitment results screen. You supply the ten results in order. The renderer does not roll for characters or manage banners.

This unofficial Python port modifies the [character results template](https://github.com/Entropy-Increase-Team/endfield-plugin/blob/32167dfd5dbefa0a5ccaeae20ed7f153d59a75f5/resources/gacha/role/gacha_display.html) from **[endfield-plugin](https://github.com/Entropy-Increase-Team/endfield-plugin)**. Thanks to Entropy-Increase-Team and [QingYingX](https://github.com/Entropy-Increase-Team/endfield-plugin/commit/bd32b91) for the original layout and styling. This project is independent of the game publisher and the upstream team.

**[Download the latest release](https://github.com/FIZZEZ-9/arknights-endfield-gacha-renderer/releases/latest)** · [How it works](#how-it-works) · [Customize a pull](#customize-a-pull) · [Python API](#python-api)

![Full ten-pull preview with custom rarity icons, rim-lit silhouettes and floor reflections](https://raw.githubusercontent.com/FIZZEZ-9/arknights-endfield-gacha-renderer/main/examples/endfield-star-demo.png)

[Full size · 3200 × 1626](https://raw.githubusercontent.com/FIZZEZ-9/arknights-endfield-gacha-renderer/main/examples/endfield-star-demo.png) · [Starter kit preview](examples/preview.png)

This preview uses a custom rarity icon. The starter kit draws its own stars.

## Quick start

1. Install [Python 3.12](https://www.python.org/downloads/). Use the 64-bit version on Windows.
2. Under **Assets** on the release page, download the **`-starter.zip`** file and extract it into a new writable folder.
3. On Windows, double-click **`start.bat`**. On macOS or Linux, run `python3 start.py` in that folder. The first run creates a local virtual environment and downloads dependencies.
4. Open **`result.png`**. Save a copy before running again if you want to keep it.

The demo uses eight illustrations with two repeat pulls. Replace `art/01.png` through `art/10.png` individually or edit the paths in `cards.json`.

## How it works

1. **Frame the art.** `art.py` and `framing.py` use face detection and transparency to crop portraits and prepare rim-lit silhouettes for full-body art.
2. **Draw the screens.** `render.py` uses Skia to composite portraits, rarity icons and microtext on ten panels before adding bloom.
3. **Reflect the scene.** OpenCV builds floor reflections from the screens and feet. An optional GPU path uses `gpu_floor.py` and `floor.glsl`.
4. **Finish the image.** The renderer draws foreground silhouettes and NEW badges, scales the frame and encodes the PNG. Silhouettes naturally obscure the icons and text behind them.

## Customize a pull

Keep exactly ten entries in the `cards` array. Each entry describes one slot, from left to right. For example, the first entry might look like this.

```json
{
  "art": "art/01.png",
  "rarity": "SSR",
  "layout": "auto",
  "is_new": true,
  "microtext": "RECORD {index}\nARCHIVE  /  {rarity}"
}
```

| Field | Meaning |
| --- | --- |
| `art` | Required. A still PNG, JPEG or WebP up to 16 megapixels. Relative paths start at the manifest's directory. |
| `rarity` | Required. `R`, `SR`, `SSR`, `SP` and `UR` display 3, 4, 5, 6 and 7 icons respectively. |
| `layout` | Defaults to `auto`. Use `full` for transparent full-body art or `portrait` for headshots. Opaque backgrounds produce portraits only. |
| `is_new` | Set to `true` to draw a glowing NEW badge automatically. No badge image is required. Defaults to `false`. |
| `height_cm` | Optional positive number that sets the silhouette's relative height. Omit it for automatic estimation. |
| `microtext` | Overrides the global label for this slot. Use an empty string to hide it. |

### Size and labels

Set `resolution` at the top level of `cards.json`. The renderer preserves the 1600∶813 aspect ratio.

| Preset | Output |
| --- | --- |
| `1k` (default) | 1920 × 976 |
| `2k` | 2560 × 1301 |
| `3k` | 3072 × 1561 |
| `4k` | 3840 × 1951 |

You can specify a width from 320 to 4096 pixels, such as `"resolution": 2048`. Alternatively, replace `resolution` with `"scale": 1.5` for a 2880-pixel width. Outputs wider than the internal 3200 × 1626 canvas use Lanczos upscaling.

The top-level `microtext` sets the default label below the stars. Use `\n` for a second line, `{index}` for 01 through 10 and `{rarity}` for the rank. Each line accepts up to 80 characters. Short labels are easier to read.

### Optional local assets

Place a single transparent icon in `assets/star.png` next to the manifest. The renderer repeats it for each star. Use `assets/star-SSR.png` or another rank suffix to override one rarity. Still PNGs up to 2048 pixels per side are supported. Use `assets/font.ttf` if the system font lacks the characters you need. Restart the renderer after replacing files.

Use trusted manifests and assets you have permission to use. The project does not include or download official game art, screenshots, logos or fonts.

## Command line

Run these commands from a source checkout in a virtual environment. You can also install the wheel from Releases with `python -m pip install filename.whl`. The original `pull-stage` command and `pull_stage` import remain available.

```sh
python -m pip install .
python -m pull_stage --init my-pulls --seed 42
python -m pull_stage my-pulls/cards.json --resolution 2k --microtext "RECORD {index}\n{rarity}" -o result.png
python -m pull_stage my-pulls/cards.json --width 2048 --assets my-pulls/assets -o custom.png
python -m pull_stage my-pulls/cards.json --scale 0.5 -o small.png
```

Command-line size and label settings override manifest defaults. Legacy manifests containing a plain array of ten cards still work.

## Python API

After creating `my-pulls` with the command above, run the following from the same directory.

```python
from pathlib import Path
from pull_stage import Card, Renderer

root = Path("my-pulls")
ranks = ["R", "SR", "R", "SSR", "SP", "UR", "R", "SR", "R", "SSR"]
cards = [
    Card(root / "art" / f"{i:02}.png", rank, layout="full", is_new=i in (5, 6))
    for i, rank in enumerate(ranks, 1)
]
with Renderer(resolution="2k", assets_dir=root / "assets",
              microtext="RECORD {index}\n{rarity}") as renderer:
    Path("result.png").write_bytes(renderer.png(cards, floor_seed=42))
```

- Reuse a `Renderer` for batches. Fix `floor_seed` or `--seed` to reproduce the floor pattern. Use a private `cache_dir` or `--cache-dir` for persistent framing data and silhouette masks.
- OpenCV encodes PNGs by default. Run `python -m pip install ".[fast]"` for ISA-L. The encoder rounds each RGB channel to the nearest multiple of three, changing it by at most one level.
- For optional GPU acceleration, run `python -m pip install ".[gpu]"` and use `--gpu` or `Renderer(gpu=True)`. This requires EGL and OpenGL 4.3, with automatic CPU fallback.
- Run `python -m unittest discover -s tests -v` from a source checkout to run the tests.

## AI development and maintenance

**AI wrote 100% of the new and modified code in this subproject.** The original template, third-party libraries and detection model are the work of their respective authors.

As the maintainer, I cannot independently review code, resolve conflicts or merge changes. Issues with reproduction steps, environment details and examples are welcome. Pull requests may remain unmerged. If I accept a change, AI will handle review, edits and merging.

## License and credits

The code retains the upstream [AGPL-3.0 license](LICENSE). Thanks to [nagadomi](https://github.com/nagadomi/lbpcascade_animeface) for the illustrated-face detector. Its XML file retains the original MIT notice. See [NOTICE.md](NOTICE.md) for sources and changes.
