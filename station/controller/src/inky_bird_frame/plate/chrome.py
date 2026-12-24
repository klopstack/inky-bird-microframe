"""Decorative chrome: title (centred on the PAGE), the dual zero-based
body-length scale, and the label-free palette stamp grid beneath the
gauge (wave-5.2 grammar). All drawing is deterministic."""
from __future__ import annotations

import math
import re

from PIL import ImageDraw

from .constants import (INK, INK_SOFT, H, RULE_X0, SCALE_X_IN, SCALE_X_CM,
                        SCALE_Y_BOT, SCALE_Y_TOP, TITLE_MID, W)
from .fonts import Pen, wrap
from .measure import amounts



def scale_bounds(length_text: str) -> tuple[int, int]:
    """Zero-based dual-scale upper bounds (in_hi, cm_hi) from the profile's
    length string, e.g. '5.5-6 in (approx 14-15 cm)' -> (6, 15). Converts
    when only one unit is present. Raises instead of guessing: the profile
    is validated upstream, so unparseable bounds are a data error (D-024)."""
    lengths = [a for a in amounts(length_text) if a.kind == "length"]
    ins = [a.value / 2.54 for a in lengths if a.system == "us"]
    cms = [a.value for a in lengths if a.system == "metric"]
    in_max = max(ins) if ins else (max(cms) * 0.3937008 if cms else None)
    cm_max = max(cms) if cms else (max(ins) * 2.54 if ins else None)
    if in_max is None or cm_max is None:
        raise ValueError(f"no parseable length units in {length_text!r}")
    # round() first: 1.1 m is 110.00000000000001 cm
    in_max, cm_max = round(in_max, 6), round(cm_max, 6)
    step_in, step_cm = major_step(in_max, 1), major_step(cm_max, 5)
    return (max(1, math.ceil(in_max / step_in) * step_in),
            max(5, math.ceil(cm_max / step_cm) * step_cm))


def major_step(top: float, smallest: int) -> int:
    """Labelled-tick spacing that keeps a scale to at most 20 labels."""
    return next(s for s in (1, 5, 10, 20, 50, 100, 200) if s >= smallest and top / s <= 20)


def swatch_rgb(name: str,
               table: dict[str, tuple[int, int, int]]) -> tuple[int, int, int]:
    """Colour-name lexicon lookup (full phrase -> 2 words -> 1 word).
    Unknown names warn and fall back to a neutral grey (never crash the
    plate; the profile validator catches upstream)."""
    norm = name.strip().rstrip(".").lower()
    for key in (norm, " ".join(norm.split()[:2]), norm.split()[0] if norm else ""):
        if key and key in table:
            return table[key]
    print(f"warning: no swatch colour for {name!r}; using neutral")
    return (136, 136, 136)


def draw_title(d: ImageDraw.ImageDraw, p: Pen, common: str,
               scientific: str, family: str) -> None:
    x_mid = TITLE_MID  # centred on the page (owner spec 2026-10-06)
    ft = p.f("bold", "title")
    d.text((x_mid - d.textlength(common, font=ft) / 2, 0.018 * H),
           common, font=ft, fill=INK)
    fti = p.f("it", "sub")
    d.text((x_mid - d.textlength(scientific, font=fti) / 2, 0.076 * H),
           scientific, font=fti, fill=INK)
    ftf = p.f("it", "fam")
    d.text((x_mid - d.textlength(family, font=ftf) / 2, 0.100 * H),
           family, font=ftf, fill=INK_SOFT)


def draw_dual_scale(d: ImageDraw.ImageDraw, p: Pen, profile: dict) -> None:
    """ZERO-BASED dual gauge, bottom->top, unit letters atop: inches on the
    left rail (integer marks + half-minors), cm on the right rail (5-cm
    marks + 1-cm minors). Bounds parsed from the profile, never hardcoded.
    (cm 1-cm graduation: owner 2026-10-07 — terminals correct, but the cm
    rail lacked per-centimetre ticks.)
    The former 'SCHEMATIC GAUGE' caption is retired: the stamp grid now
    owns the space beneath the gauge (owner spec 2026-10-06)."""
    in_hi, cm_hi = scale_bounds(profile["measurements"]["length"])
    fhead = p.f("bold", "head")
    ftick = p.f("reg", "tick")
    fui = p.f("bold", "cap")

    hx = RULE_X0 + 8
    scale = 1.0
    while d.textlength("BODY LENGTH", font=fhead) > W - hx - 30 and scale > 0.5:
        scale -= 0.02
        fhead = Pen(p.sc, scale=scale).f("bold", "head")
    d.text((hx, 0.130 * H), "BODY LENGTH", font=fhead, fill=INK)
    yy = 0.151 * H
    parts = re.split(r"\s+(?=\()", profile["measurements"]["length"])
    for line in [ln for part in parts for ln in wrap(d, part, ftick, W - hx - 30)]:
        d.text((hx, yy), line, font=ftick, fill=INK)
        yy += p.lead * 0.8
    d.text((SCALE_X_IN - d.textlength("in", font=fui) / 2, 0.196 * H),
           "in", font=fui, fill=INK)
    d.text((SCALE_X_CM - d.textlength("cm", font=fui) / 2, 0.196 * H),
           "cm", font=fui, fill=INK)
    d.line([(SCALE_X_IN, SCALE_Y_TOP), (SCALE_X_IN, SCALE_Y_BOT)],
           fill=INK, width=5)
    d.line([(SCALE_X_CM, SCALE_Y_TOP), (SCALE_X_CM, SCALE_Y_BOT)],
           fill=INK, width=5)

    def pos(v: float, mx: float) -> float:
        return SCALE_Y_BOT - (SCALE_Y_BOT - SCALE_Y_TOP) * (v / mx)

    # inches: labelled majors; minors are half inches, or whole ones on a big bird
    step = major_step(in_hi, 1)
    minor = 0.5 if step == 1 else step / 5
    for i in range(round(in_hi / minor)):
        if (i * minor) % step == 0:
            continue
        yv = pos(i * minor, in_hi)
        d.line([(SCALE_X_IN, yv), (SCALE_X_IN - 26, yv)], fill=INK, width=2)
    for v in range(0, in_hi + 1, step):
        yv = pos(v, in_hi)
        d.line([(SCALE_X_IN, yv), (SCALE_X_IN - 46, yv)], fill=INK, width=4)
        lab = str(v)
        d.text((SCALE_X_IN - 56 - d.textlength(lab, font=ftick), yv - 22),
               lab, font=ftick, fill=INK)
    # cm: 5-cm majors labelled, 1-cm minors (wave 5.5, owner 2026-10-07)
    step = major_step(cm_hi, 5)
    for v in range(0, cm_hi + 1, step // 5):
        if v % step == 0:
            continue
        yv = pos(float(v), cm_hi)
        d.line([(SCALE_X_CM, yv), (SCALE_X_CM - 26, yv)], fill=INK, width=2)
    for v in range(0, cm_hi + 1, step):
        yv = pos(v, cm_hi)
        d.line([(SCALE_X_CM, yv), (SCALE_X_CM - 46, yv)], fill=INK, width=4)
        lab = str(v)
        d.text((SCALE_X_CM - 56 - d.textlength(lab, font=ftick), yv - 22),
               lab, font=ftick, fill=INK)


def stamp_grid_plan(profile: dict) -> list[dict]:
    """LABEL-FREE palette grid beneath the gauge (owner spec 2026-10-06):
    2 columns, 2-3 rows (3 only when >4 colours), laid out inside
    STAMP_ZONE with even gutters. Bracketed qualifiers are stripped from
    names ("Crimson red (males)"). Entries: name/rgb/cx/cy, consumed by
    imaging.paint_stamps (pre-Draw). More than 6 colours is a data error —
    fail loud rather than crowd (scale_bounds doctrine)."""
    from .constants import (PALETTE_SWATCHES, STAMP_CHIP, STAMP_COLS,
                            STAMP_ZONE)
    names: list[str] = []
    for full in profile.get("palette", []):
        nm = full.split("(")[0].strip()
        if nm:
            names.append(nm)
    if not 1 <= len(names) <= STAMP_COLS * 3:
        raise ValueError(f"palette grid supports 1-{STAMP_COLS * 3} colours, "
                         f"got {len(names)}")
    zx0, zy0, zx1, zy1 = STAMP_ZONE
    zw, zh = zx1 - zx0, zy1 - zy0
    nrows = -(-len(names) // STAMP_COLS)  # ceildiv
    gx = (zw - STAMP_COLS * STAMP_CHIP) / (STAMP_COLS + 1)
    gy = (zh - nrows * STAMP_CHIP) / (nrows + 1)
    plan = []
    for i, nm in enumerate(names):
        r, c = divmod(i, STAMP_COLS)
        plan.append(dict(
            name=nm, rgb=swatch_rgb(nm, PALETTE_SWATCHES),
            cx=zx0 + gx + STAMP_CHIP / 2 + c * (STAMP_CHIP + gx),
            cy=zy0 + gy + STAMP_CHIP / 2 + r * (STAMP_CHIP + gy)))
    return plan
