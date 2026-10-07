#!/usr/bin/env python3
"""DIAGNOSTIC (throwaway): measure the River corridor for the t13 final
hero under obstacle-regime variants, and dry-run the real FlowWriter to
see where lines collapse / the cursor explodes. Pure CPU.

Owner 2026-10-07: "the text isn't wrapping at all" (static mode was the
fallback after flow overflowed) + proposal to use a model-produced mask
for wrapping. Deterministic regimes are measured FIRST; a vision mask is
the escalation path if no regime yields a workable corridor.
"""
from __future__ import annotations

import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "controller" / "src"))
sys.path.insert(0, str(HERE))
import inky_bird_frame  # noqa: E402,F401

from PIL import Image, ImageDraw, ImageFilter  # noqa: E402

from fixtures import profile  # noqa: E402
from plate.constants import (BEHAVIOR_BOX, COL_X0, COL_X1, COL_Y0, COL_Y1,
                             H, STAMP_ZONE, STYLES, W, WING_BOX, HEAD_BOX)
from plate.fonts import Pen  # noqa: E402
from plate.layout import River  # noqa: E402
from plate.text_panels import (FlowWriter, draw_left_flow, fit_pen,  # noqa: E402
                               left_blocks)

print("geom: W,H =", W, H)
print("COL:", COL_X0, COL_X1, COL_Y0, COL_Y1,
      "| WING_BOX:", WING_BOX, "| HEAD_BOX:", HEAD_BOX,
      "| BEHAVIOR_BOX:", BEHAVIOR_BOX, "| STAMP_ZONE:", STAMP_ZONE)

img = Image.open(HERE / "artifacts" / "t13-hero-b.png")
if img.size != (W, H):
    img = img.resize((W, H), Image.LANCZOS)


def make_river(img, thr, margin, lead):
    """River with parametrised obstacle regime (mirrors layout.River)."""
    r = River(img, margin=margin, lead=lead)
    lum = img.convert("L")
    dark = lum.point(lambda v: 255 if v < thr else 0)
    k = 2 * margin + 1
    dark = dark.filter(ImageFilter.MaxFilter(k))
    s = 1 // r.scale
    mk = dark.resize((img.width // 2, img.height // 2), Image.BILINEAR)
    mk = mk.point(lambda v: 255 if v > 40 else 0)
    r.mask = mk
    r.mp = mk.load()
    return r


REGIMES = [(110, 4, "thr110 m4 spy"), (100, 4, "thr100 m4")]

blocks = left_blocks(profile())
base = Pen(STYLES["caveat"])
scratch = Image.new("RGB", (W, H), (250, 247, 240))
d = ImageDraw.Draw(scratch)
CALLS = []
d.text = lambda pos, txt="", font=None, fill=None: CALLS.append((pos, txt))

col_avail = COL_X1 - (COL_X0 + 16) - 16

def spy_emits(wl):
    """Wrap emit(); return (log, getter) recording cursor deltas."""
    log = []

    super_emit = wl.emit  # bound method: call WITHOUT wl

    def emit(text, ft):
        before = wl.cursor
        super_emit(text, ft)
        log.append((round(before), round(wl.cursor),
                    wl.river.avail(before, wl.x0, wl.x1), text[:26]))
    wl.emit = emit
    return log


for thr, margin, tag in REGIMES:
    river = make_river(img, thr, margin, base.lead)
    river.occupy_rect(WING_BOX)
    river.occupy_rect(HEAD_BOX)
    widths = []
    y = COL_Y0
    while y < COL_Y1:
        widths.append(river.avail(y, COL_X0, COL_X1))
        y += 30
    widths_sorted = sorted(widths)
    n = len(widths_sorted)
    pct_narrow = 100 * sum(1 for wv in widths if wv < 220) / n
    # dry-run the writer (no-op text sink)
    d_call_count_before = len(CALLS)
    pc = fit_pen(d, base, blocks, COL_Y1 - COL_Y0, col_avail, mode="flow")
    try:
        wl = FlowWriter(d, river, pc, COL_X0 + 16, COL_X1 - 16,
                        COL_Y0, COL_Y1)
        log = spy_emits(wl)
        draw_left_flow(wl, blocks)
        result = (f"FIT lead={pc.lead:.0f} cursor={wl.cursor:.0f} "
                  f"lines={len(log)}")
    except AssertionError as e:
        result = f"OVERFLOW {e}"
    print(f"[{tag}] avail px: min {widths_sorted[0]} "
          f"p10 {widths_sorted[n // 10]} med {statistics.median(widths_sorted):.0f} "
          f"max {widths_sorted[-1]} | <220px bands: {pct_narrow:.0f}% | {result}")
    if "spy" in tag:
        big = [(b, a, av, t) for (b, a, av, t) in log if a - b > 60]
        print(f"    lead={pc.lead:.0f} "
              f"emissions={len(log)} accelerated(>60px)={len(big)}")
        for b, a, av, t in big[:40]:
            print(f"      y {b}->{a} ({a - b:+d}) avail@cur={av} | {t!r}")
