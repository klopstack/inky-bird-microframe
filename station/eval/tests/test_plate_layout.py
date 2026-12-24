"""Unit tests — plate.layout (River free-interval engine) on synthetic
obstacle fields: no model, no profile, pure geometry."""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from plate.layout import River  # noqa: E402

W, H, LEAD = 400, 300, 40.0


def _canvas_with_block(block: tuple[int, int, int, int]) -> Image.Image:
    """Bright canvas (all free) with one dark barrier."""
    im = Image.new("RGB", (W, H), (250, 248, 240))
    d = ImageDraw.Draw(im)
    d.rectangle(list(block), fill=(10, 10, 10))
    return im


def _river(block) -> River:
    r = River(_canvas_with_block(block))
    r.lead_ref = LEAD
    return r


def test_clear_band_is_full_width():
    r = _river((W + 20, H + 20, W + 40, H + 40))  # block fully off-canvas
    assert r.avail(50, 0, W) > 0.95 * W


def test_barrier_splits_runs():
    # Wall at x 150..250; a band crossing it must report at most ~150.
    r = _river((150, 0, 250, H))
    assert r.avail(50, 0, W) <= 160
    # Widest free run is the left side (~150, minus dilation).
    assert 100 < r.avail(50, 0, W) <= 160


def test_place_respects_barrier():
    r = _river((150, 0, 250, H))
    left = r.place(50, 0, W, 100)
    assert left is not None and left < 150
    # A 300-px line cannot fit in any single run -> None.
    assert r.place(50, 0, W, 300) is None


def test_dark_detection():
    r = _river((0, 100, W, 200))
    assert r.dark((10, 120, 100, 150)) is True
    assert r.dark((10, 10, 100, 40)) is False


def test_occupy_rect_blocks_band():
    r = River(Image.new("RGB", (W, H), (250, 248, 240)))
    r.lead_ref = LEAD
    assert r.place(50, 0, W, 100) is not None
    r.occupy_rect((0, 20, 140, 280))
    assert r.avail(50, 0, 140) == 0


def test_free_areas_avoid_chrome_and_painting():
    from PIL import Image, ImageDraw

    from plate import vision_layout as V
    from plate.constants import H, W
    canvas = Image.new("RGB", (W, H), (243, 232, 219))
    ImageDraw.Draw(canvas).ellipse((500, 700, 1400, 1700), fill=(60, 50, 40))
    areas = V.free_areas(canvas)
    assert areas
    for a in areas:
        px = (a[0] * W, a[1] * H, a[2] * W, a[3] * H)
        assert V._ink_fraction(canvas, a) < 0.05
        assert not any(V._inter(px, r) > 1 for r in V.RESERVED.values())


def test_tidy_trims_a_small_overlap_but_not_a_large_one():
    from PIL import Image

    from plate import vision_layout as V
    from plate.constants import H, W
    canvas = Image.new("RGB", (W, H), (243, 232, 219))
    top = V.WING_BOX[1] / H
    small = [{"bbox": [0.02, 0.3, 0.3, top + 0.01], "segments": V.SEGMENT_ORDER}]
    boxes, errs = V.validate(V.tidy(small, canvas), V.SEGMENT_ORDER, canvas)
    assert not errs and boxes[0]["bbox"][3] < top
    large = [{"bbox": [0.08, top - 0.02, 0.4, top + 0.1], "segments": V.SEGMENT_ORDER}]
    assert V.validate(V.tidy(large, canvas), V.SEGMENT_ORDER, canvas)[1]
