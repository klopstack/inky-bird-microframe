#!/usr/bin/env python3
"""Adapter preflight after the owner's update (wave-6.4, 2026-10-08):
  A) VALID size + mask at mini scale, DESTRUCTIVE prompt, center
     protected by the mask -> proves (b): size is forwarded (output ~=
     requested, not the 896x1184 default) AND the mask still bites
     (center unchanged, surround repainted).
  B) MALFORMED size ("auto") -> must FAIL LOUD (None return via the
     bridge's new 400), not silently fall back to a rendered raster.
Mini payloads, ~1 min, ~2 small payments. Clears the hero re-roll."""
from __future__ import annotations

import base64
import io
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "controller" / "src"))
sys.path.insert(0, str(HERE))
from PIL import Image, ImageChops  # noqa: E402

from run_wave6_pilot import (PILOT_EDIT_DIALECT, PILOT_MODEL, S_PATH,  # noqa: E402
                             mask_data_url)
from exp_substrate import b64_jpeg, call  # noqa: E402

PW, PH = 544, 704  # 17x32 / 22x32 — legal dims
CX0, CY0, CX1, CY1 = 172, 224, 372, 480  # center-protected rectangle


def _diff_region(orig: Image.Image, new: Image.Image,
                 box: tuple[int, int, int, int]) -> float:
    d = ImageChops.difference(orig.crop(box), new.crop(box)).convert("L")
    return statistics.fmean(d.getdata())


def main() -> None:
    out: dict = {}

    # --- A: valid size + mask, destructive prompt -------------------------
    can = Image.open(S_PATH).convert("RGB").resize((PW, PH), Image.LANCZOS)
    m = Image.new("L", (PW, PH), 255)
    from PIL import ImageDraw
    ImageDraw.Draw(m).rectangle([CX0, CY0, CX1, CY1], fill=0)
    prompt = ("Paint a single large saturated RED CIRCLE in the very center "
              "of the canvas, and sweep light-blue brush strokes across the "
              "rest of the sheet. Keep the paper character.")
    t0 = time.time()
    png_a = call("edit", prompt, f"{PW}x{PH}", [b64_jpeg(can, PW * 6)],
                 model=PILOT_MODEL, edit_dialect=PILOT_EDIT_DIALECT or None,
                 extra_fields={"mask_url": mask_data_url(m)},
                 omit_size=False)
    dt_a = round(time.time() - t0, 1)
    if png_a is None:
        out["A_valid"] = {"result": "FAILED (None returned)", "s": dt_a}
    else:
        new = Image.open(io.BytesIO(png_a)).convert("RGB")
        center = _diff_region(can, new, (CX0, CY0, CX1, CY1))
        # surround = four strips outside the protected rect
        strips = [(0, 0, PW, CY0 - 40), (0, CY1 + 40, PW, PH),
                  (0, 0, CX0 - 40, PH), (CX1 + 40, 0, PW, PH)]
        surround = max(_diff_region(can, new, s) for s in strips)
        out["A_valid"] = {
            "result": "PASS" if (new.size == (PW, PH) and center < 1.5
                                 and surround > 8) else "CHECK MANUALLY",
            "returned_raster": new.size,
            "center_meandiff": round(center, 2),
            "surround_max_meandiff": round(surround, 2),
            "s": dt_a}
        new.save("/tmp/opencode/probe-a-output.png")

    # --- B: malformed size must 400 (fail loud, no silent fallback) --------
    t0 = time.time()
    try:
        png_b = call("edit", "Make no changes to this sheet.", "auto",
                     [b64_jpeg(can, PW * 6)], model=PILOT_MODEL,
                     edit_dialect=PILOT_EDIT_DIALECT or None,
                     omit_size=False)
        dt_b = round(time.time() - t0, 1)
        out["B_malformed"] = {
            "result": ("FAIL-LOUD (400 surfaced as None)"
                       if png_b is None else
                       "REGRESSION: silently rendered "
                       f"{Image.open(io.BytesIO(png_b)).size}"),
            "s": dt_b}
    except Exception as e:  # noqa: BLE001
        out["B_malformed"] = {"result": f"FAIL-LOUD (raised {type(e).__name__})",
                              "detail": str(e)[:200]}

    import json
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
