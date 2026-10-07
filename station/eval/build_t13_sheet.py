#!/usr/bin/env python3
"""Phase 2 — A/B grid comparison sheet (runs after run_phase2_gen.py).

One strip per subject: legacy (t12/t11) | t13-A | t13-B, each labelled
with its ground_flat verdict + timing from artifacts/gen-t13.log.

Usage: python3 build_t13_sheet.py
Output: /tmp/opencode/t13-grid-compare.png
"""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
ART = HERE / "artifacts"
OUT = Path("/tmp/opencode/t13-grid-compare.png")

STRIPS = [
    ("hero", "t11-u1-illustration.png",
     ["t13-hero-a.png", "t13-hero-b.png"]),
    ("wing", "t12-wing-study.png",
     ["t13-wing-a.png", "t13-wing-b.png"]),
    ("head", "t12-head-study.png",
     ["t13-head-b.png", "t13-head-a.png"]),
]
CELL_W = 560


def log_stats() -> dict[str, dict]:
    stats: dict[str, dict] = {}
    p = ART / "gen-t13.log"
    if p.exists():
        for line in p.read_text().splitlines():
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            stats.setdefault(rec["job"], {}).update(
                {"verdict": rec["verdict"], "sigma": rec["sigma"],
                 "elapsed_s": rec["elapsed_s"], "attempt": rec["attempt"]})
    return stats


def cell(image: Path, label: str, stats: dict) -> Image.Image | None:
    if not image.exists():
        return None
    im = Image.open(image).convert("RGB")
    im.thumbnail((CELL_W, CELL_W + 80))
    sub = ""
    if image.name in stats:
        s = stats[image.name]
        sub = f" ground: {s['verdict']} sig={s['sigma']} {s['elapsed_s']}s @{s['attempt']}"
    c = Image.new("RGB", (im.width + 8, im.height + 34), (235, 230, 210))
    c.paste(im, (4, 30))
    ImageDraw.Draw(c).text((6, 8), label + sub, fill=(20, 20, 20))
    return c


def main() -> None:
    import sys
    subjects = [a.lower() for a in sys.argv[1:]] or None
    stats = log_stats()
    rows = []
    for subj, legacy, variants in STRIPS:
        if subjects and subj not in subjects:
            continue
        cells = []
        leg_label = {"hero": "t11 hero (legacy)", "wing": "t12 wing (legacy)",
                     "head": "t12 head (legacy)"}[subj]
        lc = cell(ART / legacy, leg_label, {})
        if lc:
            cells.append(lc)
        for v in variants:
            c = cell(ART / v, f"{v} ", stats)
            if c:
                cells.append(c)
        if not cells:
            continue
        row = Image.new("RGB", (sum(c.width for c in cells) + 12,
                                max(c.height for c in cells) + 8), (220, 215, 195))
        x = 4
        for c in cells:
            row.paste(c, (x, 4))
            x += c.width + 8
        rows.append(row)
    if not rows:
        print("nothing to compare yet (grid still running?)")
        return
    W = max(r.width for r in rows)
    sheet = Image.new("RGB", (W + 8, sum(r.height for r in rows) + 16), (210, 205, 185))
    y = 4
    for r in rows:
        sheet.paste(r, (4, y))
        y += r.height + 8
    OUT.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(OUT)
    print(f"wrote {OUT} {sheet.size}")


if __name__ == "__main__":
    main()
