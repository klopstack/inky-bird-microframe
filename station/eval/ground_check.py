#!/usr/bin/env python3
"""D-028 — the `ground_flat` gate precondition (deterministic, species-
neutral, PIL-only).

The flat-ground generation contract (owner ruling 2026-10-06) mandates
ALL plate art on a perfectly flat, untextured solid ground. This check
enforces it mechanically: the GATE polices flatness (strict); the
compositor's match_paper polices hue (tolerant) — see DECISIONS.md D-028.

Metrics (grayscale):
  ring_sigma     std-dev of the border-ring luminance (outer 1% of the
                 shorter side, min 4 px)
  corner_delta   max |corner-patch median - ring median| over the four
                 24 px corner patches (subject-independent ground proxy)
  outlier_frac   fraction of ring pixels >10 luminance levels from the
                 ring median (catches grain/mottle a low sigma misses)

Initial limits (calibrate on the first contract-clean asset):
  sigma <= 4.0 AND corner_delta <= 6.0 AND outlier_frac <= 0.05

SCOPE (D-028 rider 3, 2026-10-06): STUDIES only. The hero is EXEMPT —
its textured watercolor-paper ground with subtle vignette is the plate's
page substrate (owner-restored); hero ground metrics are logged
descriptively, ungated.

Usage: python3 ground_check.py IMG [IMG ...]   (prints one JSON per image)
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from PIL import Image

SIGMA_LIMIT = 4.0
CORNER_DELTA_LIMIT = 6.0
OUTLIER_LIMIT = 0.05
PATCH = 24


def _median(vals: list[int]) -> float:
    s = sorted(vals)
    return float(s[len(s) // 2])


def _stats(g: Image.Image) -> tuple[float, float, float]:
    w, h = g.size
    strip = max(4, min(w, h) // 100)
    ring = (list(g.crop((0, 0, w, strip)).getdata())
            + list(g.crop((0, h - strip, w, h)).getdata())
            + list(g.crop((0, strip, strip, h - strip)).getdata())
            + list(g.crop((w - strip, strip, w, h - strip)).getdata()))
    n = len(ring)
    mean = sum(ring) / n
    sigma = math.sqrt(sum((v - mean) ** 2 for v in ring) / n)
    med = _median(ring)
    outlier = sum(1 for v in ring if abs(v - med) > 10) / n
    px = g.load()

    def cmed(x0: int, y0: int) -> float:
        p = [px[x, y] for y in range(y0, min(h, y0 + PATCH))
             for x in range(x0, min(w, x0 + PATCH))]
        return _median(p)

    corner_delta = max(abs(m - med) for m in (
        cmed(PATCH, 0), cmed(w - 2 * PATCH, 0),
        cmed(PATCH, h - 2 * PATCH), cmed(w - 2 * PATCH, h - 2 * PATCH)))
    return sigma, corner_delta, outlier


def ground_flat(path) -> dict:
    g = Image.open(str(path)).convert("L")
    sigma, corner_delta, outlier = _stats(g)
    return {
        "file": str(path),
        "passed": (sigma <= SIGMA_LIMIT
                   and corner_delta <= CORNER_DELTA_LIMIT
                   and outlier <= OUTLIER_LIMIT),
        "sigma": round(sigma, 3),
        "corner_delta": round(corner_delta, 2),
        "outlier_frac": round(outlier, 4),
        "limits": {"sigma": SIGMA_LIMIT,
                   "corner_delta": CORNER_DELTA_LIMIT,
                   "outlier": OUTLIER_LIMIT},
    }


if __name__ == "__main__":
    for arg in __import__("sys").argv[1:]:
        print(json.dumps(ground_flat(arg), ensure_ascii=False))
