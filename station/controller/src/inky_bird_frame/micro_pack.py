"""Pack a canonical display image into the EL133UF1 960,000-byte panel buffer.

Owned code (patch 3, D-018). Reproduces Pimoroni inky (MIT) at commit 29e1af8,
``inky_el133uf1.py`` ``set_image()`` and ``show()``, without needing numpy or a
panel. Byte equality with inky is asserted in ``tests/test_micro_pack.py``.
"""

from __future__ import annotations

import io

from .images import HARDWARE_SIZE

FRAME_BYTES = 960_000

# inky's SATURATED_PALETTE and DESATURATED_PALETTE blended at saturation 0.5.
_SATURATED = (
    (0, 0, 0),
    (161, 164, 165),
    (208, 190, 71),
    (156, 72, 75),
    (61, 59, 94),
    (58, 91, 70),
)
_DESATURATED = (
    (0, 0, 0),
    (255, 255, 255),
    (255, 255, 0),
    (255, 0, 0),
    (0, 0, 255),
    (0, 255, 0),
)
_PALETTE = [
    int(s * 0.5 + d * 0.5)
    for saturated, desaturated in zip(_SATURATED, _DESATURATED, strict=True)
    for s, d in zip(saturated, desaturated, strict=True)
]
# Palette index to panel colour code; the panel has no code 4.
_CODES = bytes((0, 1, 2, 3, 5, 6)) + bytes(250)
_HIGH_CODES = bytes(code << 4 for code in _CODES)


def _pack_half(pixels: bytes) -> bytes:
    high = pixels[::2].translate(_HIGH_CODES)
    low = pixels[1::2].translate(_CODES)
    packed = int.from_bytes(high, "big") | int.from_bytes(low, "big")
    return packed.to_bytes(len(high), "big")


def pack_display_image(image_bytes: bytes) -> bytes:
    """Return the left controller half followed by the right half."""

    from PIL import Image

    with Image.open(io.BytesIO(image_bytes)) as source:
        image = source.convert("RGB")
    if image.size != HARDWARE_SIZE:
        raise ValueError(f"display image size {image.size} does not match {HARDWARE_SIZE}")
    palette_image = Image.new("P", (1, 1))
    palette_image.putpalette(_PALETTE)
    indexed = image.quantize(6, palette=palette_image, dither=Image.Dither.FLOYDSTEINBERG)
    # ROTATE_270 is counter-clockwise, so this equals numpy.rot90(region, -1).
    portrait = indexed.transpose(Image.Transpose.ROTATE_270)
    width, height = portrait.size
    middle = width // 2
    packed = b"".join(
        _pack_half(portrait.crop(box).tobytes())
        for box in ((0, 0, middle, height), (middle, 0, width, height))
    )
    if len(packed) != FRAME_BYTES:
        raise ValueError(f"packed frame has {len(packed)} bytes, expected {FRAME_BYTES}")
    return packed
