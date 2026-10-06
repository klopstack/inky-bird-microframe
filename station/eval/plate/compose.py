"""Compose pipeline — ordered assembly of a full plate (wave-5.2 grammar).

ImageDraw buffer discipline: every canvas-MUTATING paste (studies, brush
stamps) happens BEFORE the single Draw instance is created.

Order:
    load/resize -> flatten (RGBA hero onto PAPER_BASE) -> paper sample
    -> retrofit veil (alpha=0 skips)
    -> AUDIT hero ink inside the study zones (owner spec: the study
       silhouettes mark where the MAIN IMAGE MUST NOT DRAW; advisory
       warning here, owned by the hero prompt in production)
    -> SOFT CARVE of the hero beneath each study (feathered paper pocket,
       heavier on the head — the study's breathing room)
    -> silhouette-cut study pastes (wing / head)
    -> stamp-grid pixels (label-free, beneath the gauge)
    -> Draw: title (centred on the page) -> left column (static | River
             flow around the hero) -> Behavior (top-right, flows around
             the hero) -> study captions -> zero-based dual scale
    -> save; if any section was LLM-reworded to fit, the audit file
       <plate>.reword.json is written beside it (D-022)

Deterministic end-to-end for identical inputs (including the reword
cache); the golden test asserts double-run byte-identity.
"""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw

from .chrome import draw_dual_scale, draw_title, stamp_grid_plan
from .constants import (BEHAVIOR_BOX, CAPTION_Y, CARVE_MARGIN_HEAD,
                        CARVE_MARGIN_WING, COL_X0, COL_X1, COL_Y0, COL_Y1,
                        CREAM_INK, HEAD_BOX, H, INK_SOFT, STYLES, W,
                        WING_BOX)
from .fonts import Pen
from .imaging import (audit_zone_ink, bg_color, carve_zone, flatten_rgba,
                      paint_stamps, paste_study, wipe)
from .layout import build_river
from .text_panels import (FlowWriter, behavior_block, draw_behavior_flow,
                          draw_behavior_static, draw_left_flow,
                          draw_left_static, fit_pen, left_blocks, prepare)


def compose(src: Path, profile: dict, species, out: Path, style: str,
            alpha: float = 0.82, feather: int = 12, flow: bool = False,
            wing: Path | None = None, head: Path | None = None,
            caption_wing: str = "wing study",
            caption_head: str = "head study") -> None:
    img = Image.open(src)
    if img.size != (W, H):
        img = img.resize((W, H), Image.LANCZOS)
    img = flatten_rgba(img)
    paper = bg_color(img)
    if alpha > 0:
        img = wipe(img, paper, alpha, feather)

    for wn in audit_zone_ink(img, {"wing study": WING_BOX,
                                   "head study": HEAD_BOX}):
        print(f"WARN: {wn}")

    # Soft quiet pockets under the studies (owner 2026-10-06: the background
    # gets a soft cutout so the studies breathe; heavier margin on the head).
    # AFTER the audit (violations still surface), BEFORE the pastes.
    img = carve_zone(img, WING_BOX, CARVE_MARGIN_WING, paper)
    img = carve_zone(img, HEAD_BOX, CARVE_MARGIN_HEAD, paper)

    # --- canvas-mutating pastes (pre-Draw) ----------------------------------
    if wing:
        paste_study(img, WING_BOX, wing, paper)
    if head:
        paste_study(img, HEAD_BOX, head, paper)
    paint_stamps(img, stamp_grid_plan(profile))

    # --- vector work ------------------------------------------------------------
    d = ImageDraw.Draw(img)
    p = Pen(STYLES[style])
    draw_title(d, p, species.common_name, species.scientific_name,
               profile["family"])

    bx0, by0, bx1, by1 = (int(v) for v in BEHAVIOR_BOX)
    col_avail = COL_X1 - (COL_X0 + 16) - 16
    beh_avail = (bx1 - 8) - (bx0 + 8)
    mode = "flow" if flow else "static"
    changes: list[dict] = []

    col_blocks = left_blocks(profile)
    pc = fit_pen(d, p, col_blocks, COL_Y1 - COL_Y0, col_avail, mode)
    col_prep, ch = prepare(d, pc, col_blocks, COL_Y1 - COL_Y0, col_avail,
                           style, "left column")
    changes.extend(ch)

    b_blk = behavior_block(profile)
    pb = None
    if b_blk is not None:
        pb = fit_pen(d, p, [b_blk], by1 - by0, beh_avail, mode)
        b_prep, ch = prepare(d, pb, [b_blk], by1 - by0, beh_avail, style,
                             "behavior")
        changes.extend(ch)

    if flow:
        river = build_river(img, pc.lead)
        river.occupy_rect(WING_BOX)
        river.occupy_rect(HEAD_BOX)
        wl = FlowWriter(d, river, pc, COL_X0 + 16, COL_X1 - 16, COL_Y0,
                        COL_Y1)
        draw_left_flow(wl, col_prep)
        if b_blk is not None:
            wb = FlowWriter(d, river, pb, bx0 + 8, bx1 - 8, by0, by1)
            draw_behavior_flow(wb, b_prep[0])
    else:
        draw_left_static(d, pc, col_prep)
        if b_blk is not None:
            draw_behavior_static(d, pb, b_prep[0], BEHAVIOR_BOX)

    def caption(text: str, box) -> None:
        """Hand-lettered study caption, ink-adapted: a study's silhouette
        zone may sit over hero ink (the audit warns when it does), so the
        lettering flips to cream when the backdrop under it is dark."""
        cx = (box[0] + box[2]) / 2
        ty = CAPTION_Y
        tw = d.textlength(text, font=fcap)
        reg = img.crop((int(cx - tw / 2 - 4), int(ty) - 2,
                        int(cx + tw / 2 + 4), int(ty) + 46))
        lum = sorted(reg.convert("L").resize((8, 2)).getdata())[8]
        d.text((cx - tw / 2, ty), text, font=fcap,
               fill=CREAM_INK if lum < 175 else INK_SOFT)

    fcap = p.f("it", "cap")
    if wing:
        caption(caption_wing, WING_BOX)
    if head:
        caption(caption_head, HEAD_BOX)
    draw_dual_scale(d, p, profile)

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
