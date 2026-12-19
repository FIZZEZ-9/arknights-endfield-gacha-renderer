"""Prepare portraits and cache lighting masks for transparent artwork."""

from contextlib import suppress
from hashlib import sha256
from io import BytesIO
import json
from math import isfinite
from pathlib import Path
from uuid import uuid4

import cv2
import numpy as np
from PIL import Image, ImageOps

from .framing import (
    analyze_framing, art_bounds, estimate_standing_height_cm, frame_standing_figure, screen_portrait,
)


MAX_PIXELS = 16_000_000
SHADOW_LIGHT = {
    "R": ((0, 0, 1), (57, 119, 227)),
    "SR": ((0, 0, 1), (99, 67, 226)),
    "SSR": ((1, 1, 0), (240, 211, 60)),
    "SP": ((1, 0, 0), (243, 94, 50)),
    "UR": ((0, 1, 1), (79, 241, 197)),
}
# Face alignment and lighting can be refreshed independently of the art bounds.
ART_CACHE_VERSION = "art-v1"
FRAMING_VERSION = "face-v2"
LIGHTING_VERSION = "light-v4"
SILHOUETTE_SIZE = (440, 690)
LIGHTING_REFERENCE_HEIGHT = 345


def silhouette_height(image: Image.Image) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Approximate broad body volumes and fine folds in the same pixel units."""
    scale = max(1, image.height / LIGHTING_REFERENCE_HEIGHT)
    alpha = np.pad(np.asarray(image.getchannel("A"), dtype=np.float32) / 255, 2)
    gray = np.pad(np.asarray(image.convert("L"), dtype=np.float32), 2)
    distance = cv2.distanceTransform((alpha >= .4).astype(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    painted = gray * alpha

    def smooth(values, radius):
        return cv2.GaussianBlur(values, (0, 0), radius * scale, borderType=cv2.BORDER_CONSTANT)

    # Smooth out the ridges where distance fields from opposite edges meet.
    # A wider profile rounds the shoulders even where strands split the outline.
    shape = np.sqrt(distance / scale)
    body = 2.7 * smooth(shape, .8) + 3.5 * smooth(shape, 4.5)
    # Normalized blurs keep the transparent background out of painted details.
    fine = smooth(painted, .9) / np.maximum(smooth(alpha, .9), .01)
    base = smooth(painted, 4) / np.maximum(smooth(alpha, 4), .01)
    folds = np.tanh((fine - base) / 65) * np.clip(distance / (3 * scale), 0, 1)
    return (body + 1.25 * folds) * scale, distance, folds


def silhouette_light_mask(image: Image.Image) -> Image.Image:
    """Bake directional backlight, occlusion and weak reflected light once per illustration."""
    relief, distance, folds = silhouette_height(image)
    scale = max(1, image.height / LIGHTING_REFERENCE_HEIGHT)
    dy, dx = np.gradient(relief)
    nz = 1 / np.sqrt(dx * dx + dy * dy + 1)
    nx, ny = -dx * nz, -dy * nz
    light_x, light_y = .8, -.6
    facing = light_x * nx + light_y * ny

    # Sample the height field toward the upper-right light. Recessed folds
    # and inner edges under overhangs receive less light than exposed tips.
    horizon = np.zeros_like(relief)
    for radius in (3, 8, 16):
        step = radius * scale
        shift = np.float32([[1, 0, light_x * step], [0, 1, light_y * step]])
        ahead = cv2.warpAffine(relief, shift, relief.shape[::-1], flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
        horizon = np.maximum(horizon, (ahead - relief) / step)
    visibility = 1 / (1 + 4 * horizon)

    # Very narrow strands should not become bright filaments.
    radius = round(6 * scale)
    neighborhood = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * radius + 1,) * 2)
    local_radius = cv2.dilate(distance, neighborhood) / scale
    support = np.clip((local_radius - 1) / 6, 0, 1)

    # A broad normal selects exposed planes. The fine normal breaks the
    # highlight into short glints along hair, shoulders and overlapping cloth.
    broad_y, broad_x = np.gradient(cv2.GaussianBlur(relief, (0, 0), 3 * scale))
    broad_z = 1 / np.sqrt(1 + broad_x ** 2 + broad_y ** 2)
    exposure = -(light_x * broad_x + light_y * broad_y) * broad_z
    grazing = np.clip((exposure - .22) / .58, 0, 1) ** 2
    key = np.maximum(0, facing - .38 * nz)
    glint = np.maximum(0, .84 * facing + .54 * nz) ** 12
    edge = np.exp(-np.maximum(0, distance / scale - 1) / 4.5)
    rows = np.arange(relief.shape[0], dtype=np.float32)[:, None] - 2
    elevation = np.clip(1 - rows / image.height, 0, 1)
    strength = (82 * key ** 2 + 172 * glint) * (.18 + .82 * grazing) * edge

    # Pick out the lit lip of overlapping shapes just inside the silhouette.
    # Suppress texture on planes facing the viewer and on the unlit side.
    lip = np.clip((folds - .115) * 3.2, 0, 1)
    inward = np.clip(1 - distance / (14 * scale), 0, 1)
    strength += 292 * lip * inward * np.maximum(0, exposure)
    strength *= visibility * (.48 + .78 * elevation)

    # Only a trace of light reaches folds away from the outer contour.
    strength += 6 * np.maximum(0, facing) ** 2 * visibility
    fill = np.maximum(0, -.85 * nx - .52 * ny - .44 * nz)
    strength += (98 * fill ** 3 + 96 * lip * fill) * edge
    bounce = np.exp(-elevation / .09) * np.clip(elevation * image.height / (4 * scale), 0, 1)
    strength += 65 * bounce * edge * np.maximum(0, ny - .38 * nz) ** 2
    strength *= (.22 + .78 * support) * np.clip(distance / scale, 0, 1)
    light_mask = Image.fromarray(np.rint(np.clip(strength[2:-2, 2:-2], 0, 255)).astype(np.uint8))
    return Image.merge("LA", (light_mask, image.getchannel("A")))


def color_silhouette(mask: Image.Image, rarity: str) -> Image.Image:
    shade, light = SHADOW_LIGHT[rarity]
    strength, alpha = mask.split()
    shadow = Image.composite(Image.new("RGB", mask.size, light), Image.new("RGB", mask.size, shade), strength)
    shadow.putalpha(alpha)
    return shadow


def light_silhouette(image: Image.Image, rarity: str) -> Image.Image:
    return color_silhouette(silhouette_light_mask(image), rarity)


def _write_cache(path: Path, data: bytes) -> None:
    """Publish complete files atomically. The cache is optional on read-only disks."""
    temporary = path.with_suffix(f".{uuid4().hex}.tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary.write_bytes(data)
        temporary.replace(path)
    except OSError:
        with suppress(OSError):
            temporary.unlink(missing_ok=True)


def _read_framing(path: Path, size: tuple[int, int]):
    try:
        bounds, face, full_body = json.loads(path.read_bytes())
        if type(full_body) is not bool or (full_body and bounds is None):
            return None
        if bounds is not None:
            left, top, right, bottom = bounds
            if (not all(type(value) is int for value in bounds)
                    or not (0 <= left < right <= size[0] and 0 <= top < bottom <= size[1])):
                return None
        if face is not None:
            x, eyes, width = face
            if not (all(type(value) in (int, float) and isfinite(value) for value in (x, eyes, width)) and width > 0):
                return None
        return bounds, face, full_body
    except (OSError, ValueError, TypeError, OverflowError):
        return None


def _load_or_bake_mask(image: Image.Image, path: Path | None) -> Image.Image:
    if path is not None:
        try:
            with Image.open(path, formats=["PNG"]) as cached:
                if cached.mode == "LA" and all(actual <= limit for actual, limit in zip(cached.size, SILHOUETTE_SIZE)):
                    return cached.copy()
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
            pass

    silhouette = image.copy()
    silhouette.thumbnail(SILHOUETTE_SIZE, Image.Resampling.LANCZOS)
    mask = silhouette_light_mask(silhouette)
    if path is not None:
        buffer = BytesIO()
        mask.save(buffer, format="PNG", compress_level=1)
        _write_cache(path, buffer.getvalue())
    return mask


def _load_framed_art(path: Path, layout: str, cache_dir: Path | None):
    framing_path = mask_path = None
    source: Path | BytesIO = path
    if cache_dir is not None and layout in ("auto", "portrait", "full"):
        data = path.read_bytes()
        source = BytesIO(data)
        key = sha256(data).hexdigest()
        folder = cache_dir / ART_CACHE_VERSION
        framing_path = folder / f"{key}.{layout}.{FRAMING_VERSION}.json"
        mask_path = folder / f"{key}.{LIGHTING_VERSION}.png"
    with Image.open(source, formats=["PNG", "JPEG", "WEBP"]) as original:
        if original.width * original.height > MAX_PIXELS or getattr(original, "is_animated", False):
            raise ValueError("Expected a still image of at most 16 megapixels")
        image = ImageOps.exif_transpose(original).convert("RGBA")
    if image.getchannel("A").getextrema()[1] < 32:
        raise ValueError("Artwork is fully transparent")

    framing = _read_framing(framing_path, image.size) if framing_path is not None else None
    bounds = framing[0] if framing is not None else art_bounds(image)
    if bounds is not None:
        image = image.crop(bounds)
    if framing is None:
        face, full_body = analyze_framing(image, layout, transparent=bounds is not None)
        if framing_path is not None:
            _write_cache(framing_path, json.dumps((bounds, face, full_body)).encode("ascii"))
    else:
        _, face, full_body = framing
    return image, face, full_body, mask_path


def _estimate_height(image, face, full_body) -> float | None:
    if not full_body or face is None:
        return None
    _, eyes, face_width = face
    return estimate_standing_height_cm((image.height - eyes) / face_width)


def prepare_card(
    path: Path, layout: str, rarity: str, screen_width: int = 147, *,
    density: int = 1, height_cm: float | None = None, cache_dir: Path | None = None,
) -> tuple[Image.Image, Image.Image | None, bool]:
    image, face, full_body, mask_path = _load_framed_art(path, layout, cache_dir)

    if height_cm is None:
        height_cm = _estimate_height(image, face, full_body)
    bust, face_aligned = screen_portrait(
        image, face, full_body, screen_width, density=density, height_cm=height_cm,
    )
    shadow = None
    if full_body:
        shadow = color_silhouette(_load_or_bake_mask(image, mask_path), rarity)
        if face is not None:
            x, eyes, face_width = face
            scale_x, scale_y = shadow.width / image.width, shadow.height / image.height
            face = (x * scale_x, eyes * scale_y, face_width * scale_x)
        shadow = frame_standing_figure(shadow, face, screen_width, density, height_cm=height_cm)
    return bust, shadow, face_aligned
