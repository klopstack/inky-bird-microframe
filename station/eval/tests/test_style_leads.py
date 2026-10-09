"""Lead invariant (wave-6.5 defect guard, 2026-10-09): each style's lead
must clear the worst consecutive-line transition of its faces — measured
from the actual font files, not from memory. The old tuned leads sat
BELOW full line height, so descenders crossed into the next line and the
paper backing scraped them: the "faded bottom of every line" defect.

Transitions checked (the ones that actually stack in a flow/static panel):
  val(reg) full line  = ascent + descent of the value face
  head(bold/reg) descent -> val ascent  = the heading-over-text pair
Lead must be >= worst + 2px AA buffer. See the STYLES comment in
plate/constants.py for the derivation history."""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import ImageFont

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

from plate.constants import STYLES  # noqa: E402

BUFFER_PX = 2


def _metrics(path, size, weight):
    f = ImageFont.truetype(str(path), size)
    if f.path.endswith(".ttf") and "Caveat" in str(path):
        f.set_variation_by_axes([weight])
    return f.getmetrics()  # (ascent, descent)


def test_leads_clear_full_line_height():
    for name, sc in STYLES.items():
        sz = sc["sizes"]
        worst = 0.0
        # val -> val (reg face at value size)
        va, vd = _metrics(sc["paths"]["reg"], sz["val"], 400)
        worst = max(worst, va + vd)
        # head -> val (heading descent hanging into the first text line)
        ha, hd = _metrics(sc["paths"]["bold"], sz["head"], 700)
        worst = max(worst, hd + va)
        assert sc["lead"] >= worst + BUFFER_PX, (
            f"style {name!r}: lead {sc['lead']} < worst transition "
            f"{worst:.0f}px + {BUFFER_PX} buffer — descenders will cross "
            f"into the next line (see wave-6.5 defect, 2026-10-09)")
