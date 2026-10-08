"""Compose pipeline — ordered assembly of a full plate (wave-5.2 grammar).

ImageDraw buffer discipline: every canvas-MUTATING paste (studies, brush
stamps) happens BEFORE the single Draw instance is created.

Order:
    load/resize -> flatten (RGBA hero onto PAPER_BASE) -> paper sample
    -> retrofit veil (alpha=0 skips)
    -> AUDIT hero ink inside the study zones (INFORMATIONAL only, wave
       5.4: the owner finds hero ink grazing the studies/gauge aesthetically
       ALIVE — the plate is a collage, not a sterile layout; no carve, no
       forced exclusion)
    -> silhouette-cut study pastes (wing / head, uncaptioned per the
       reference plate)
    -> stamp-grid pixels (label-free, beneath the gauge)
    -> Draw: title (centred on the page) -> left column (static | River
             flow around the hero) -> Behavior (top-right, flows around
             the hero) -> zero-based dual scale
    -> save; if any section was LLM-reworded to fit, the audit file
       <plate>.reword.json is written beside it (D-022)

Deterministic end-to-end for identical inputs (including the reword
cache); the golden test asserts double-run byte-identity.
"""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from .chrome import draw_dual_scale, draw_title, stamp_grid_plan
from .constants import (BEHAVIOR_BOX, COL_X0, COL_X1, COL_Y0, COL_Y1,
                        HEAD_BOX, H, STYLES, TITLE_MID, W, WING_BOX)
from .fonts import Pen
from .imaging import (audit_zone_ink, bg_color, flatten_rgba, paint_stamps,
                      paste_study, wipe)
from .layout import build_river, corridor_capacity
from .text_panels import (FlowWriter, behavior_block, draw_behavior_flow,
                          draw_behavior_static, draw_left_flow,
                          draw_left_static, fit_pen, left_blocks, prepare)


def _title_backing(img: Image.Image, p: Pen, common: str, scientific: str,
                   family: str, paper: tuple[int, int, int]) -> None:
    """Feathered paper scrape behind the page-centred title trio (wave-6
    backing mode). The wave-6 hero's branch reaches the top edge
    left-of-centre, right where the centred title sits — the backing keeps
    the lettering legible exactly as the line backings do, and the owner's
    'title centred on the page' rule (2026-10-06) stays intact."""
    dd = ImageDraw.Draw(img)
    half = max(dd.textlength(common, font=p.f("bold", "title")),
               dd.textlength(scientific, font=p.f("it", "sub")),
               dd.textlength(family, font=p.f("it", "fam"))) / 2 + 30
    x0, x1 = int(TITLE_MID - half), int(TITLE_MID + half)
    y0, y1 = int(H * 0.012), int(H * 0.122)
    m = Image.new("L", (x1 - x0, y1 - y0), 0)
    ImageDraw.Draw(m).rounded_rectangle(
        [8, 8, m.width - 9, m.height - 9], radius=20, fill=215)
    m = m.filter(ImageFilter.GaussianBlur(9))
    img.paste(Image.new("RGB", m.size, paper), (x0, y0), m)


def vector_pass(d: ImageDraw.ImageDraw, img: Image.Image, profile: dict,
                species, style: str, *, flow: bool = False,
                hero_alpha: Image.Image | None = None,
                backing: bool = False,
                paper: tuple[int, int, int] | None = None,
                ) -> list[dict]:
    """Vector phase of a plate (wave-6.2, 2026-10-07): title, left
    column, Behavior, dual scale — SHARED by compose() and the wave-6
    pilot assembler. Canvas-mutating pastes (studies, stamps, backings
    except the line ones) belong to the CALLER and must precede its Draw
    instance. Returns the reword changes for the D-022 audit file.

    Wave-6 text-stage upgrades (owner-ratified 2026-10-07):
      * flow mode builds the river FIRST, optionally seeded with the
        hero's exact cutout alpha, and the fit/prepare budgets are driven
        by the MEASURED corridor capacity (10th pct of free-run widths
        down the span) instead of the static box width — the wave-5
        blow-up root;
      * FlowWriter.emit RAISES Overflow instead of drawing blindly on a
        crowded band;
      * every text line (and the title band) gets a feathered
        substrate-paper backing when `backing` is on (owner step 8).

    The non-flow path performs byte-identical work to wave-5 (no river,
    no backing, static widths), keeping the wave-5 goldens meaningful."""
    p = Pen(STYLES[style])
    if backing and paper is not None:
        _title_backing(img, p, species.common_name,
                       species.scientific_name, profile["family"], paper)
    draw_title(d, p, species.common_name, species.scientific_name,
               profile["family"])

    bx0, by0, bx1, by1 = (int(v) for v in BEHAVIOR_BOX)
    col_avail = COL_X1 - (COL_X0 + 16) - 16
    beh_avail = (bx1 - 8) - (bx0 + 8)
    mode = "flow" if flow else "static"
    changes: list[dict] = []

    # wave-6: budget from MEASURED corridor capacity (flow mode only)
    col_fit_avail, beh_fit_avail = col_avail, beh_avail
    river = None
    if flow:
        river = build_river(img, lead=p.lead, hero_alpha=hero_alpha)
        river.occupy_rect(WING_BOX)
        river.occupy_rect(HEAD_BOX)
        col_fit_avail = min(
            col_avail, corridor_capacity(river, COL_X0 + 16, COL_X1 - 16,
                                         COL_Y0, COL_Y1, p.lead))
        beh_fit_avail = min(
            beh_avail, corridor_capacity(river, bx0 + 8, bx1 - 8, by0, by1,
                                         p.lead))

    col_blocks = left_blocks(profile)
    pc = fit_pen(d, p, col_blocks, COL_Y1 - COL_Y0, col_fit_avail, mode)
    col_prep, ch = prepare(d, pc, col_blocks, COL_Y1 - COL_Y0,
                           col_fit_avail, style, "left column")
    changes.extend(ch)

    b_blk = behavior_block(profile)
    pb = None
    if b_blk is not None:
        pb = fit_pen(d, p, [b_blk], by1 - by0, beh_fit_avail, mode)
        b_prep, ch = prepare(d, pb, [b_blk], by1 - by0, beh_fit_avail, style,
                             "behavior")
        changes.extend(ch)

    if flow:
        assert river is not None
        wk_base = img if (backing and paper is not None) else None
        wk_paper = paper if (backing and paper is not None) else None
        river.lead_ref = pc.lead
        wl = FlowWriter(d, river, pc, COL_X0 + 16, COL_X1 - 16, COL_Y0,
                        COL_Y1, base=wk_base, paper=wk_paper)
        draw_left_flow(wl, col_prep)
        if b_blk is not None:
            river.lead_ref = pb.lead
            wb = FlowWriter(d, river, pb, bx0 + 8, bx1 - 8, by0, by1,
                            base=wk_base, paper=wk_paper)
            draw_behavior_flow(wb, b_prep[0])
    else:
        draw_left_static(d, pc, col_prep)
        if b_blk is not None:
            draw_behavior_static(d, pb, b_prep[0], BEHAVIOR_BOX)

    draw_dual_scale(d, p, profile)
    return changes


def compose(src: Path, profile: dict, species, out: Path, style: str,
            alpha: float = 0.82, feather: int = 12, flow: bool = False,
            wing: Path | None = None, head: Path | None = None,
            hero_alpha: Image.Image | None = None,
            backing: bool = False) -> None:
    img = Image.open(src)
    if img.size != (W, H):
        img = img.resize((W, H), Image.LANCZOS)
    img = flatten_rgba(img)
    paper = bg_color(img)
    if alpha > 0:
        img = wipe(img, paper, alpha, feather)

    for wn in audit_zone_ink(img, {"wing study": WING_BOX,
                                   "head study": HEAD_BOX}):
        print(f"note: {wn} (collage intent — hero ink may graze study "
              f"zones; owner ruling wave 5.4)")

    # --- canvas-mutating pastes (pre-Draw) ----------------------------------
    if wing:
        paste_study(img, WING_BOX, wing, paper)
    if head:
        paste_study(img, HEAD_BOX, head, paper)
    paint_stamps(img, stamp_grid_plan(profile))

    # --- vector work ------------------------------------------------------------
    d = ImageDraw.Draw(img)
    changes = vector_pass(d, img, profile, species, style, flow=flow,
                          hero_alpha=hero_alpha, backing=backing,
                          paper=paper)

    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    if changes:
        (out.with_suffix(".reword.json")).write_text(
            json.dumps({"plate": out.name, "style": style,
                        "changes": changes}, indent=1, ensure_ascii=False))
    print(f"[{style}|a={alpha}{'|flow' if flow else ''}] wrote {out.name} "
          f"({out.stat().st_size:,} bytes)"
          + (f" | reworded: {[c['section'] for c in changes]}"
             if changes else ""))
