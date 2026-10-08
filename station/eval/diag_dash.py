#!/usr/bin/env python3
"""Why does the dash grid survive the tone erase? Pixel-level truth:
per-rim-strip S-paper luma (vignette check), deviation histograms,
the actual RGB of the most-deviant pixels (does the tone match the
erase window?), and magnified triptych strips (S / final / delta x8)
for visual reading."""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageChops

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "controller" / "src"))
sys.path.insert(0, str(HERE))

ART = HERE / "artifacts"

REGIONS = {
    "top-zone0": (0, 1737, 702, 1757),
    "bot-zone0": (0, 2338, 702, 2368),
    "top-zone1": (527, 1737, 1283, 1757),
    "left-zone1": (517, 1747, 537, 2368),
    "right-zone1": (1273, 1747, 1293, 2368),
}


def weighted_median(hist: list[int]) -> float:
    tot = sum(hist)
    cum = 0
    for v, c in enumerate(hist):
        cum += c
        if cum >= tot / 2:
            return v
    return -1


def main() -> None:
    S = Image.open(ART / "exp-S.png").convert("RGB")
    F = Image.open(ART / "pilot-plate-artwork.png").convert("RGB")
    Sl, Fl = S.convert("L"), F.convert("L")
    Flp, Slp = Fl.load(), Sl.load()
    Fr, Fg, Fb = [b.load() for b in F.split()[:3]]
    Sr, Sg, Sb = [b.load() for b in S.split()[:3]]

    for name, (x0, y0, x1, y1) in REGIONS.items():
        sc = Sl.crop((x0, y0, x1, y1))
        fc = Fl.crop((x0, y0, x1, y1))
        dev = ImageChops.difference(sc, fc)
        dh = dev.histogram()
        n_dev = sum(dh[11:])
        n15 = sum(dh[16:])
        med_s = weighted_median(sc.histogram())
        print(f"== {name} {x1 - x0}x{y1 - y0}: S-luma median={med_s:.0f} "
              f"px>10:{n_dev} px>15:{n15}")
        # top-6 deviant pixels with their RGB pairs
        best = []
        for y in range(y0, y1):
            for x in range(x0, x1):
                best.append(abs(Flp[x, y] - Slp[x, y]), x, y)
        best.sort(reverse=True)
        for dv, x, y in best[:6]:
            print(f"   ({x},{y}) d={dv} S=({Sr[x,y]},{Sg[x,y]},{Sb[x,y]}) "
                  f"F=({Fr[x,y]},{Fg[x,y]},{Fb[x,y]})")

    # triptych strips for visual reading: S | final | delta x8
    for name, (x0, y0, x1, y1) in (("top-zone0", (0, 1727, 702, 1767)),
                                   ("bot-zone0", (0, 2328, 702, 2368)),
                                   ("top-zone1", (527, 1727, 1283, 1767))):
        rows = []
        for src, mul in ((S, 1), (F, 1)):
            c = src.crop((x0, y0, x1, y1))
            rows.append(c)
        d = ImageChops.difference(rows[0], rows[1]).point(
            lambda v: min(255, v * 8))
        strip = Image.new("RGB", (max(c.width for c in rows),
                                  sum(c.height for c in rows) + 8),
                          (250, 247, 240))
        y = 0
        for c in rows + [d]:
            strip.paste(c, (0, y))
            y += c.height + 4
        strip = strip.resize((strip.width * 2, strip.height * 2),
                             Image.NEAREST)
        strip.save(f"/tmp/opencode/dashdiag-{name}.png")
    print("strips: dashdiag-top-zone0.png dashdiag-bot-zone0.png "
          "dashdiag-top-zone1.png")


if __name__ == "__main__":
    main()
