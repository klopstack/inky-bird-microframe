#!/usr/bin/env python3
"""Wing A/B — GEN-ONLY ARM (2026-10-07): corrected grammar, NO
reference image. Complement of the reference-conditioned roll (active
pilot-wing.png, roll-4). Question per the head A/B doctrine: does the
corrected TEXT alone carry the species wing pattern, or is the
photograph still the primary carrier? (The head's defining bill could
NOT be carried by prompt space alone.) Output:
artifacts/pilot-wing-noref.png — the plate keeps the ref-cond wing as
its active asset; this artefact is the control datum."""
from __future__ import annotations

import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "controller" / "src"))
sys.path.insert(0, str(HERE))
from PIL import Image  # noqa: E402

from run_wave6_pilot import (ART, H, S_PATH, W, W6_SUBSTRATE,  # noqa: E402
                             WING_LEAD, WING_W6_BODY, call_stage,
                             journal, log_entry)
from exp_substrate import b64_jpeg  # noqa: E402

WW, WH = 1200, 900


def main() -> None:
    wx0, wy0 = (W - WW) // 2, (H - WH) // 2
    s_crop = Image.open(S_PATH).convert("RGB").crop(
        (wx0, wy0, wx0 + WW, wy0 + WH))
    # no REF_PREFIX — it promises reference photographs that do not
    # accompany this call
    p = WING_LEAD + WING_W6_BODY + W6_SUBSTRATE
    journal("wing-noref-grammaronly", p)
    out = ART / "pilot-wing-noref.png"
    t0 = time.time()
    png = call_stage("edit", p, f"{WW}x{WH}", [b64_jpeg(s_crop, 1200)])
    if png is None:
        raise SystemExit("noref wing edit failed")
    out.write_bytes(png)
    log_entry(stage="wing-noref", kind="edit(grammar-only-no-ref)",
              size=f"{WW}x{WH}", elapsed_s=round(time.time() - t0, 1),
              bytes=len(png),
              prompt="prompt-pilot-wing-noref-grammaronly.txt")
    print("SAVED", out)


if __name__ == "__main__":
    main()
