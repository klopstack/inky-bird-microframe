#!/usr/bin/env python3
"""Deterministic + one-vision-call read of the first canonical pilot
composite (run 1, 2026-10-07; head/hero qwen-image, wing u1).

Fixes the assembly-log audit-order slip (the runner audited AFTER the
study paste, so its "hero ink" percentages measured study presence).
Here: hero-only intrusion is recomputed from the raw hero artifact.

Also quantifies:
  - dash-survival: deviation-from-master-S pixels inside a 28px band
    around each ghost rectangle perimeter, in the FINAL artwork
  - hero-pass drift envelope (diff_stats vs S) against the u1
    whisper/shout reference envelopes
  - deterministic gates on the studies + the Qwen3.8 artifact probe
    on the finished artwork (text/structure)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "controller" / "src"))
sys.path.insert(0, str(HERE))

from exp_substrate import diff_stats  # noqa: E402
from qc_checks import artifact_probe, border_ink  # noqa: E402
from run_wave6_pilot import (H, W,  # noqa: E402
                             cutout_figure, ghost_boxes,
                             substrate_noise_lo, undraw_dashes)
from ground_check import ground_flat  # noqa: E402
from plate.imaging import audit_zone_ink  # noqa: E402

ART = HERE / "artifacts"


def main() -> None:
    S = Image.open(ART / "exp-S.png").convert("RGB")
    hr = Image.open(ART / "pilot-hero.png").convert("RGB")
    fin = Image.open(ART / "pilot-plate-artwork.png").convert("RGB")
    gb = ghost_boxes()
    lo = max(12, substrate_noise_lo(S) + 4)

    # 1) TRUE hero-only ghost intrusion (hero cutout on S, no studies)
    base = S.copy()
    fig = cutout_figure(hr, lo=lo, hi=max(44, lo + 32))
    base.paste(fig, (0, 0), fig.split()[3])
    undraw_dashes(base, S, gb)  # same corrected order as the runner
    hero_only = audit_zone_ink(
        base, {f"hero-only zone{i} (+100 ghost)": g
               for i, g in enumerate(gb)})

    # 2) dash-survival in the final artwork (band around ghost rims)
    band = Image.new("L", (W, H), 0)
    dr = ImageDraw.Draw(band)
    t = 28
    for (x0, y0, x1, y1) in gb:
        dr.rectangle([x0 - t, y0 - t, x1 + t, y0 + t], fill=255)
        dr.rectangle([x0 - t, y1 - t, x1 + t, y1 + t], fill=255)
        dr.rectangle([x0 - t, y0, x0 + t, y1], fill=255)
        dr.rectangle([x1 - t, y0, x1 + t, y1], fill=255)
    band_m = band.point(lambda v: 255 if v > 128 else 0)
    dev = ImageChops.difference(S.convert("L"), fin.convert("L")) \
        .point(lambda v: 255 if v > 15 else 0)
    inter = ImageChops.multiply(band_m, dev)
    bh = band_m.histogram()
    ih = inter.histogram()
    surv = sum(ih[1:])
    band_n = sum(bh[1:])
    # HONEST variant: hero content (cutout alpha) in the band — feather
    # fringe, branch/tail crossings — is legitimate ink, not dash
    # residue. Excluded so the metric measures what the metric claims.
    fa = cutout_figure(hr, lo=lo, hi=max(44, lo + 32)).split()[3]
    hm = fa.point(lambda v: 255 if v > 8 else 0)
    band2 = ImageChops.subtract(band_m, hm)
    dev_h = ImageChops.subtract(dev, hm)
    surv_x = sum(ImageChops.multiply(band2, dev_h).histogram()[1:])

    # 3) hero-pass drift envelope vs S (qwen-image shout/whisper read)
    dl = ImageChops.difference(S.convert("L"), hr.convert("L"))
    drift = diff_stats(dl)

    # 4) deterministic gates on the studies
    head_g = ground_flat(str(ART / "pilot-head-female.png"))
    head_b = border_ink(str(ART / "pilot-head-female.png"), gate=True)
    wing_g = ground_flat(str(ART / "pilot-wing.png"))
    wing_b = border_ink(str(ART / "pilot-wing.png"), gate=True)

    out = {
        "hero_only_intrusion": hero_only or "none (below 3%)",
        "dash_survival": {"band_px": band_n, "deviant_px": surv,
                          "frac": round(surv / max(1, band_n), 4),
                          "deviant_px_excl_hero": surv_x,
                          "frac_excl_hero": round(surv_x / max(1, band_n), 4)},
        "hero_drift_vs_S": drift,
        "head_ground": head_g, "head_border": head_b,
        "wing_ground_descriptive": wing_g, "wing_border": wing_b,
    }
    # 5) one vision call: text + structural artifacts on the artwork
    # (FULLY-TEXTURED plate: our deterministic typography is expected;
    # expect_text=True admits it — flags still fire on structural
    # artifacts or ink the deterministic pipeline did not draw)
    out["artifact_probe"] = artifact_probe(
        str(ART / "pilot-plate-artwork.png"), max_side=1024,
        expect_text=True)
    print(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
