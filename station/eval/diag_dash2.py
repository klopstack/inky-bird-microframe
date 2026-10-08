#!/usr/bin/env python3
"""Radial profile of the dash residue: where, relative to the NOMINAL
ghost rims, does the surviving deviation actually live? If the model
redrew the guides offset from the nominal line, this finds the ring.
Also emits magnified triptychs of the two dirtiest edges."""
from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path

from PIL import Image, ImageChops

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "controller" / "src"))
sys.path.insert(0, str(HERE))

ART = HERE / "artifacts"
from run_wave6_pilot import (cutout_figure, ghost_boxes,  # noqa: E402
                             scrub_dash_alpha,
                             substrate_noise_lo)

BOXES = [((0, 1747, 702, 2368), "zone0"),
         ((527, 1747, 1283, 2368), "zone1")]


def main() -> None:
    S = Image.open(ART / "exp-S.png").convert("RGB")
    F = Image.open(ART / "pilot-plate-artwork.png").convert("RGB")
    hr = Image.open(ART / "pilot-hero.png").convert("RGB")
    # qwen-image returns bucketed sizes (this hero: 1504x2048); the
    # runner stretches to plate size — mirror that exactly.
    if hr.size != S.size:
        hr = hr.resize(S.size)
    lo = max(12, substrate_noise_lo(S) + 4)
    fig, _ = scrub_dash_alpha(
        cutout_figure(hr, lo=lo, hi=max(44, lo + 32)),
        ghost_boxes())
    hm = fig.split()[3].point(lambda v: 255 if v > 8 else 0)

    Sl, Fl, Hm = S.convert("L").load(), F.convert("L").load(), hm.load()
    Wd, Hd = F.size
    buckets = defaultdict(int)
    total_by_line = defaultdict(int)
    for (box, tag) in BOXES:
        x0, y0, x1, y1 = box
        for o in range(-60, 61, 2):
            # horizontal lines at y0+o and y1+o
            for y in (y0 + o, y1 + o):
                if not (0 <= y < Hd):
                    continue
                for x in range(x0, min(x1, Wd)):
                    try:
                        fv, sv, hv = Fl[x, y], Sl[x, y], Hm[x, y]
                    except Exception as e:  # noqa: BLE001
                        print("ESCAPPED-h", x, y, o, tag, "sizes:",
                              F.size, S.size, hm.size, e)
                        raise SystemExit(1)
                    if fv == sv or hv:
                        continue
                    if abs(fv - sv) > 15:
                        buckets[(tag, "h", o)] += 1
            for x in (x0 + o, x1 + o):
                if not (0 <= x < Wd):
                    continue
                for y in range(y0, min(y1, Hd)):
                    try:
                        fv, sv, hv = Fl[x, y], Sl[x, y], Hm[x, y]
                    except Exception as e:  # noqa: BLE001
                        print("ESCAPPED", x, y, o, tag, "sizes:",
                              F.size, S.size, hm.size, e)
                        raise SystemExit(1)
                    if fv == sv or hv:
                        continue
                    if abs(fv - sv) > 15:
                        buckets[(tag, "v", o)] += 1
    print("radial profile (offset from nominal line -> deviant px):")
    for tag in ("zone0", "zone1"):
        row = []
        for o in range(-60, 61, 10):
            h = buckets.get((tag, "h", o), 0) + buckets.get(
                (tag, "h", o + 2), 0)
            v = buckets.get((tag, "v", o), 0) + buckets.get(
                (tag, "v", o + 2), 0)
            row.append(f"{o:+d}:{h + v}")
        print(tag, " ".join(row))

    # dirtiest edges -> triptychs
    edges = [("zone0-top", (0, 1727, 702, 1767)),
             ("zone0-bot", (0, 2328, 702, 2368)),
             ("zone1-top", (527, 1727, 1283, 1767)),
             ("zone1-left", (507, 1747, 547, 2368))]
    for name, (ex0, ey0, ex1, ey1) in edges:
        cs = S.crop((ex0, ey0, ex1, ey1))
        cf = F.crop((ex0, ey0, ex1, ey1))
        cd = ImageChops.difference(cs, cf).point(
            lambda v: min(255, v * 8))
        strip = Image.new("RGB", (cs.width, cs.height * 3 + 8),
                          (250, 247, 240))
        y = 0
        for c in (cs, cf, cd):
            strip.paste(c, (0, y))
            y += c.height + 4
        z = 2 if strip.width <= 800 else 1
        strip.resize((strip.width * z, strip.height * z),
                     Image.NEAREST).save(f"/tmp/opencode/dashdiag2-{name}.png")
    print("triptychs: zone0-top zone0-bot zone1-top zone1-left "
          "(rows: S / final / delta x8)")


if __name__ == "__main__":
    main()
