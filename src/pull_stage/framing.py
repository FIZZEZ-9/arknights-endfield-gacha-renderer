"""Automatic positioning and scaling for the character art on the card screen."""

from functools import lru_cache
from math import expm1
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


FACE_WIDTH_FRACTION = .95
STANDING_FACE_WIDTH_FRACTION = 1.18
EYE_LINE_PX = 200
# Full-body and portrait screen heights in the settlement layout.
SCREEN_HEIGHT = {True: 559, False: 613}
FACE_CASCADE = Path(__file__).with_name("lbpcascade_animeface.xml")
STANDING_BODY_HEIGHT = 238
STANDING_REFERENCE_CM = 120
STANDING_MAX_HEIGHT = 295
STANDING_SIDE_BLEED = .14
Face = tuple[float, float, float]


@lru_cache(maxsize=1)
def _face_cascade_xml() -> str:
    return FACE_CASCADE.read_text(encoding="utf-8")


def find_face(image: Image.Image, upper_only: bool) -> Face | None:
    """Return the illustrated face's center, approximate eye line, and width."""
    search_height = max(1, round(image.height * .48)) if upper_only else image.height
    search = image.crop((0, 0, image.width, search_height))
    search.thumbnail((720, 720), Image.Resampling.LANCZOS)
    gray = Image.composite(search.convert("L"), Image.new("L", search.size, 96), search.getchannel("A"))

    # FileStorage reads the packaged cascade without depending on OpenCV's
    # handling of non-ASCII filesystem paths on Windows.
    model = cv2.FileStorage(_face_cascade_xml(), cv2.FILE_STORAGE_READ | cv2.FILE_STORAGE_MEMORY)
    detector = cv2.CascadeClassifier()
    detector.read(model.getNode("cascade"))
    boxes, _, weights = detector.detectMultiScale3(
        cv2.equalizeHist(np.asarray(gray)), scaleFactor=1.08, minNeighbors=3,
        minSize=(24, 24), outputRejectLevels=True,
    )
    if not len(boxes):
        return None
    best = int(np.argmax(weights))
    if weights[best] < 1:
        return None
    x, y, width, height = map(int, boxes[best])
    scale_x = image.width / search.width
    scale_y = search_height / search.height
    return (x + width / 2) * scale_x, (y + height * .43) * scale_y, width * scale_x


def art_bounds(image: Image.Image) -> tuple[int, int, int, int] | None:
    """Find the visible bounds of an illustration with a transparent background."""
    alpha = image.getchannel("A")
    if alpha.getextrema()[0] >= 32:
        return None
    return alpha.point(lambda value: 255 if value >= 32 else 0).getbbox()


def _standing_face(image: Image.Image, face: Face | None) -> Face | None:
    max_eyes = image.height * .33
    min_width = image.height * .08
    if face and face[1] <= max_eyes and face[2] >= min_width:
        return face
    candidate = find_face(image, upper_only=False)
    if candidate and candidate[1] <= max_eyes and candidate[2] >= min_width:
        return candidate

    # A tighter crop changes the cascade's contrast normalization. This helps
    # with winks and dark bangs without using an outstretched arm as the anchor.
    for fraction in (.42, .33):
        head = image.crop((0, 0, image.width, max(1, round(image.height * fraction))))
        candidate = find_face(head, upper_only=False)
        if candidate and candidate[1] <= max_eyes and min_width <= candidate[2] <= image.height * .32:
            return candidate
    if face and face[1] <= max_eyes and face[2] >= image.height * .055:
        return face
    return None


def analyze_framing(image: Image.Image, layout: str, *, transparent: bool) -> tuple[Face | None, bool]:
    """Locate the face and determine whether the trimmed illustration can stand."""
    if not transparent or layout == "portrait":
        return find_face(image, upper_only=False), False

    full_body = layout == "full" or (layout == "auto" and image.height >= image.width * 1.55)
    face = find_face(image, upper_only=True)
    if not full_body and layout == "auto" and face is not None:
        _, eyes, face_width = face
        # Capes, tails, and weapons widen the alpha bounds. Estimate the
        # figure's proportions from the amount of art below the face as well.
        full_body = eyes <= image.height * .30 and image.height - eyes >= face_width * 6
    if not full_body and layout == "auto" and image.height >= image.width * 1.25:
        # Long weapons, tails and wide skirts can make a standing figure
        # almost as wide as it is tall. A portrait usually fills its cropped
        # lower edge, whereas legs and feet leave room around the base.
        coverage = np.asarray(image.getchannel("A")) >= 32
        middle = coverage[image.height * 3 // 10:image.height * 7 // 10].mean()
        feet = coverage[image.height * 9 // 10:].mean()
        full_body = bool(.025 <= feet <= .40 and feet <= middle * .72)
    if full_body:
        return _standing_face(image, face), True
    return find_face(image, upper_only=False) or face, False


def analyze_art(image: Image.Image, layout: str) -> tuple[Image.Image, Face | None, bool]:
    """Trim transparent margins and decide whether to display a standing figure."""
    bounds = art_bounds(image)
    if bounds is not None:
        image = image.crop(bounds)
    face, full_body = analyze_framing(image, layout, transparent=bounds is not None)
    return image, face, full_body


def estimate_standing_height_cm(eye_to_ground_in_face_widths: float) -> float:
    """Estimate avatar scale from proportions in this catalog's standing art."""
    # Robust fit to the measured catalog, with lower weights for community
    # estimates. At larger proportions, head size is a weak cue for height.
    ratio = max(0, eye_to_ground_in_face_widths - 4.7)
    return max(75, 59.71 - 67.16 * expm1(-ratio / .40))


def frame_standing_figure(
    shadow: Image.Image, face: Face | None, screen_width: int, density: int, *, height_cm: float | None = None,
) -> Image.Image:
    """Scale to the measured or estimated body height and allow side bleed."""
    center = shadow.width / 2
    body_height = shadow.height * .92
    if face is not None:
        face_x, eyes, face_width = face
        center += (face_x - center) * .65
        head_top = max(0, eyes - face_width * .60)
        body_height = shadow.height - head_top
        if height_cm is None:
            height_cm = estimate_standing_height_cm((shadow.height - eyes) / face_width)

    target = STANDING_BODY_HEIGHT * (height_cm if height_cm is not None else STANDING_REFERENCE_CM) / STANDING_REFERENCE_CM
    scale = min(target / body_height, STANDING_MAX_HEIGHT / shadow.height) * density
    width, height = max(1, round(shadow.width * scale)), max(1, round(shadow.height * scale))
    shadow = shadow.resize((width, height), Image.Resampling.LANCZOS)
    center *= scale
    max_width = round(screen_width * (1 + 2 * STANDING_SIDE_BLEED) * density)
    frame_width = min(max_width, max(1, round(2 * max(center, width - center))))
    if frame_width == width and abs(center - width / 2) < .5:
        return shadow

    left = round(frame_width / 2 - center)
    framed = Image.new("RGBA", (frame_width, height))
    framed.paste(shadow, (left, 0))
    if left < 0 or left + width > frame_width:
        # Feather only the fringes of art that extends past the allowed bleed.
        fade = min(frame_width, max(2, round(screen_width * .04 * density)))
        opacity = np.ones(frame_width, dtype=np.float32)
        ramp = np.linspace(0, 1, fade)
        if left < 0:
            opacity[:fade] *= ramp
        if left + width > frame_width:
            opacity[-fade:] *= ramp[::-1]
        alpha = np.asarray(framed.getchannel("A")) * opacity
        framed.putalpha(Image.fromarray(np.rint(alpha).astype(np.uint8)))
    return framed


def _frame_face(
    image: Image.Image, face: Face, width: int, full_body: bool, density: int, height_cm: float | None,
) -> Image.Image:
    center, eye_line, face_width = face
    height = SCREEN_HEIGHT[full_body]
    # Keep the eyes close to one row. A 40 cm difference shifts them by at
    # most 24 logical pixels and changes the apparent face width by at most 12%.
    delta = 0
    target_width = width * FACE_WIDTH_FRACTION
    if full_body:
        if height_cm is not None:
            delta = max(-40, min(40, height_cm - STANDING_REFERENCE_CM))
        target_width = width * STANDING_FACE_WIDTH_FRACTION
    face_scale = 1 + delta * .003
    target_eyes = EYE_LINE_PX - delta * .6
    source_per_pixel = face_width / (target_width * face_scale)
    left = center - width * source_per_pixel / 2
    top = eye_line - target_eyes * source_per_pixel
    # EXTENT uses a fixed-size cubic filter even when reducing a source.
    # Sample above the target first so Lanczos can prefilter fine linework.
    target = (width * density, height * density)
    samples = 2 if source_per_pixel > density else 1
    framed = image.transform(
        (target[0] * samples, target[1] * samples), Image.Transform.EXTENT,
        (left, top, left + width * source_per_pixel, top + height * source_per_pixel),
        resample=Image.Resampling.BICUBIC,
    )
    return framed.resize(target, Image.Resampling.LANCZOS) if samples > 1 else framed


def upper_body_crop(image: Image.Image) -> Image.Image:
    # Use the upper body's alpha-weighted center when the face is hidden.
    face_band = image.getchannel("A").crop((0, 0, image.width, max(1, image.height // 5)))
    coverage = face_band.resize((image.width, 1), Image.Resampling.BOX).tobytes()
    half_coverage = sum(coverage) / 2
    cumulative = 0
    center = image.width / 2
    for column, pixels in enumerate(coverage):
        cumulative += pixels
        if cumulative >= half_coverage and pixels:
            center = column
            break
    bust_height = max(1, round(image.height * .57))
    bust_width = max(1, min(image.width, round(bust_height * .9)))
    left = round(center - bust_width / 2)
    return image.crop((left, 0, left + bust_width, bust_height))


def screen_portrait(
    image: Image.Image, face: Face | None, full_body: bool, screen_width: int, *, density: int = 1,
    height_cm: float | None = None,
) -> tuple[Image.Image, bool]:
    """Compose the screen layer and report whether it uses a face-aligned crop."""
    if face is not None:
        return _frame_face(image, face, screen_width, full_body, density, height_cm), True

    preview = upper_body_crop(image) if full_body else image.copy()
    preview.thumbnail((440 * density, 590 * density), Image.Resampling.LANCZOS)
    return preview, False
