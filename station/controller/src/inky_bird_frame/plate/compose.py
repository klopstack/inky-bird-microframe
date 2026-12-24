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

import hashlib
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from .chrome import draw_dual_scale, draw_title, stamp_grid_plan
from .constants import (BEHAVIOR_BOX, COL_X0, COL_X1, COL_Y0, COL_Y1,
                        HEAD_BOX, H, STYLES, TITLE_MID, W, WING_BOX)
from .fonts import Pen
from .imaging import (audit_zone_ink, bg_color, flatten_rgba, paint_stamps,
                      paste_study, wipe)
from . import reword
from . import vision_layout
from .layout import build_river, corridor_samples
from .text_panels import (FIT_MIN_SCALE, FIT_STEP, FlowWriter, Overflow,
                          behavior_block, draw_behavior_flow,
                          draw_behavior_static, draw_left_flow,
                          draw_left_static, fit_pen, left_blocks, prepare,
                          salvage_fit)

# Wave-6.4 flow-truth floor margin (px): a dry-run pass is only CERTIFIED
# when its cursor clears the zone floor by this much — the sim runs on the
# IDENTICAL river the real emit will use, so the margin only needs to
# absorb float drift / per-place grid rounding across ~40 lines.
FLOW_FLOOR_MARGIN_PX = 12.0


def _sim_flow(river, pen, blocks, x0: float, x1: float, y0: float, y1: float,
              behavior: bool = False,
              trace: list | None = None) -> tuple[float, bool]:
    """Dry-run one zone's flow on the REAL river, drawing into a discarded
    scratch canvas (no backing). Returns (cursor, completed). Uses the
    exact same place()/avail() arithmetic as the production emit, so a
    passing sim certifies the real pass (structurally, not statistically).
    `trace` collects per-block (index, y_before, y_after) when given."""
    river.lead_ref = pen.lead
    scratch = Image.new("RGB", (16, 16), (255, 255, 255))
    wl = FlowWriter(ImageDraw.Draw(scratch), river, pen, x0, x1, y0, y1,
                    trace=trace)
    try:
        if behavior:
            draw_behavior_flow(wl, blocks[0])
        else:
            draw_left_flow(wl, blocks)
    except (Overflow, AssertionError):
        return wl.cursor, False
    return wl.cursor, True


def _flow_fit(d, base_pen, river, blocks, x0: float, x1: float, y0: float,
              y1: float, style: str, zone: str, behavior: bool = False,
              report: dict | None = None) -> tuple:
    """Wave-6.4 flow-mode capacity fit: the LARGEST scale in
    [FIT_MIN_SCALE, 1.0] (step FIT_STEP) whose DRY-RUN flow clears the zone
    floor with FLOW_FLOOR_MARGIN_PX. The 10th-percentile-width budget
    (fit_pen/prepare) is a blunt surrogate — it prices EVERY line at the
    tightest pinch, so a hero that crowds the corridor mouth false-alarm
    Overflow (and pins the pen to the floor) even when the per-line flow
    is wide elsewhere on the span. Here the river ITSELF is the arbiter:
    same input as the emitter, same arithmetic. If even the minimum pen
    overflows, salvage via rewording (longest unit first, numbers verbatim,
    no ellipsis — the owner-ratified escape) and re-certify with a fresh
    sim; still failing -> Overflow WITH EVIDENCE (silence is a data error).
    Returns (pen, blocks, changes)."""
    floor = y1 - FLOW_FLOOR_MARGIN_PX
    n_steps = int(round((1.0 - FIT_MIN_SCALE) / FIT_STEP))
    for i in range(n_steps + 1):
        s = round(1.0 - i * FIT_STEP, 2)
        pen = Pen(base_pen.sc, scale=s)
        cursor, ok = _sim_flow(river, pen, blocks, x0, x1, y0, y1,
                               behavior=behavior)
        if ok and cursor <= floor:
            if report is not None:
                report[zone] = {"scale": s,
                                "margin_px": round(y1 - cursor, 1),
                                "salvaged": False}
            return pen, blocks, []
    # Minimum-pen dry-run still overflows -> the content must shrink.
    # ESCALATING salvage, max 2 rounds: on a failed sim the unplaced
    # remainder is only partly observable (the cursor sticks at the last
    # placed line), so the deficit estimate floors at (2*round) lines and
    # grows; each round re-certifies against the REAL river before
    # declaring victory.
    pen = Pen(base_pen.sc, scale=FIT_MIN_SCALE)
    samp = corridor_samples(river, x0, x1, y0, y1, pen.lead)
    med_w = float(sorted(samp)[len(samp) // 2]) if samp else max(0.0, x1 - x0)

    def zone_sim(trial_blocks: list) -> bool:
        """The dry-run-sim oracle for reword candidates in this zone."""
        c, ok = _sim_flow(river, pen, trial_blocks, x0, x1, y0, y1,
                          behavior=behavior)
        return ok and c <= floor

    # Cache salt: a sim-certified rewrite is river/hero-specific and must
    # never be reused against a different hero's corridor.
    salt = "flow|" + zone + "|" + hashlib.sha1(
        river.mask.tobytes()).hexdigest()[:12]
    work_blocks, changes = blocks, []
    cursor, ok = 0.0, False
    rw_note = None
    for rnd in (1, 2):
        trace: list = []
        cursor, ok = _sim_flow(river, pen, work_blocks, x0, x1, y0, y1,
                               behavior=behavior, trace=trace)
        if ok and cursor <= floor:
            break
        last_y = max([cursor] + [t[2] for t in trace])
        deficit = (math.ceil(max(last_y - floor, 0.0) / pen.lead)
                   + (0 if ok else 2 * rnd))
        try:
            work_blocks, ch = salvage_fit(d, pen, work_blocks, med_w,
                                          deficit, style, zone,
                                          zone_sim=zone_sim, salt=salt,
                                          phys_lines=(y1 - y0) / pen.lead - 2)
        except reword.RewordError as e:
            # Units have hit their legal compression bounds (0.4x
            # floor) — no further progress is possible this round;
            # the final re-sim below delivers the loud verdict.
            rw_note = f"reword at legal limits ({str(e)[:160]})"
            break
        changes.extend(ch)
    # FINAL certification on the post-salvage blocks (the in-loop sims
    # feed deficit math; this one is the claim):
    cursor, ok = _sim_flow(river, pen, work_blocks, x0, x1, y0, y1,
                           behavior=behavior)
    if not ok or cursor > floor:
        secs = sorted({c["section"] for c in changes})
        raise Overflow(
            f"{zone}: dry-run flow exhausts the corridor even at scale "
            f"{FIT_MIN_SCALE} after {len(changes)} reword round(s) "
            f"(cursor {cursor:.0f} vs floor {floor:.0f}; last deficit "
            f"{deficit} line(s); reworded: {secs or 'none'}"
            + (f"; {rw_note}" if rw_note else "") + ")")
    if report is not None:
        report[zone] = {"scale": FIT_MIN_SCALE,
                        "margin_px": round(y1 - cursor, 1),
                        "salvaged": True,
                        "reworded": sorted({c["section"] for c in changes})}
    return pen, work_blocks, changes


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


def _seg_key(blk: dict) -> str:
    """Canonical vision-layout segment name for a panel block."""
    if blk["kind"] == "measurements":
        return "measurements"
    return {"Habitat": "habitat", "Field marks": "field_marks",
            "Behavior": "behavior"}.get(blk.get("label"),
                                        blk.get("label", "?").lower())


def vector_pass(d: ImageDraw.ImageDraw, img: Image.Image, profile: dict,
                species, style: str, *, flow: bool = False,
                hero_alpha: Image.Image | None = None,
                backing: bool = False,
                paper: tuple[int, int, int] | None = None,
                report: dict | None = None,
                layout_mode: str = "fixed",
                ) -> list[dict]:
    """Vector phase of a plate (wave-6.2, 2026-10-07): title, left
    column, Behavior, dual scale — SHARED by compose() and the wave-6
    pilot assembler. Canvas-mutating pastes (studies, stamps, backings
    except the line ones) belong to the CALLER and must precede its Draw
    instance. Returns the reword changes for the D-022 audit file.

    Wave-6 text-stage upgrades (owner-ratified 2026-10-07; refined
    wave-6.4 2026-10-09):
      * flow mode builds the river FIRST, optionally seeded with the
        hero's exact cutout alpha, and its capacity is ARBITRATED BY THE
        DRY-RUN FLOW SIMULATION (_flow_fit: largest pen scale whose sim
        clears the zone floor; reword salvage; Overflow with evidence) —
        the earlier 10th-pct-width budget (the wave-5 blow-up fix) is a
        blunt surrogate that false-alarms when the hero crowds the
        corridor mouth; the static path keeps the width-budget fit;
      * FlowWriter.emit RAISES Overflow instead of drawing blindly on a
        crowded band;
      * every text line (and the title band) gets a feathered
        substrate-paper backing when `backing` is on (owner step 8).

    The non-flow path performs byte-identical work to wave-5 (no river,
    no backing, static widths), keeping the wave-5 goldens meaningful."""
    p = Pen(STYLES[style])
    under_title = hero_alpha is None or hero_alpha.crop(
        (int(W * 0.2), int(H * 0.012), int(W * 0.8), int(H * 0.122))).getextrema()[1] > 0
    if backing and paper is not None and under_title:
        _title_backing(img, p, species.common_name,
                       species.scientific_name, profile["family"], paper)
    draw_title(d, p, species.common_name, species.scientific_name,
               profile["family"])

    bx0, by0, bx1, by1 = (int(v) for v in BEHAVIOR_BOX)
    col_avail = COL_X1 - (COL_X0 + 16) - 16
    beh_avail = (bx1 - 8) - (bx0 + 8)
    mode = "flow" if flow else "static"
    changes: list[dict] = []

    # wave-6.4: the FLOW path is arbitrated by the DRY-RUN FLOW SIMULATION
    # on the real river (_flow_fit): the 10th-percentile-width budget
    # prices every line at the tightest pinch and false-alarm Overflows
    # when the hero crowds the corridor mouth, blind to the flow's
    # per-line adaptivity. The STATIC path keeps fit_pen/prepare at the
    # box width — byte-identical to wave-5/6 (goldens unchanged).
    river = None
    col_blocks = left_blocks(profile)
    b_blk = behavior_block(profile)
    pc = pb = None
    col_prep, b_prep = col_blocks, None
    vision = flow and layout_mode == "vision"
    v_boxes: list[dict] = []
    v_pens: dict = {}
    v_prepped: dict = {}
    if vision:
        # wave-6.5 (owner ruling 2026-10-09): zone boxes come from the
        # VISION LAYOUT pass — propose on the pre-text composite,
        # validate, certify per box by the dry-run sim; NO fixed-layout
        # fallback (Overflow on exhaustion). The fixed zones below are
        # untouched for layout_mode="fixed".
        river = build_river(img, lead=p.lead, hero_alpha=hero_alpha)
        river.occupy_rect(WING_BOX)
        river.occupy_rect(HEAD_BOX)
        vm = img.copy()  # title already on img; dual scale lands later
        draw_dual_scale(ImageDraw.Draw(vm), p, profile)
        blocks_by_seg: dict[str, dict] = {}
        for blk in col_blocks:
            blocks_by_seg[_seg_key(blk)] = blk
        if b_blk is not None:
            blocks_by_seg["behavior"] = b_blk
        v_boxes, v_pens, v_prepped, ch, _v_meta = vision_layout.decide_layout(
            d, river, blocks_by_seg, style, vm, p, _flow_fit,
            report=report)
        changes.extend(ch)
    elif flow:
        river = build_river(img, lead=p.lead, hero_alpha=hero_alpha)
        river.occupy_rect(WING_BOX)
        river.occupy_rect(HEAD_BOX)
        pc, col_prep, ch = _flow_fit(d, p, river, col_blocks,
                                     COL_X0 + 16, COL_X1 - 16, COL_Y0,
                                     COL_Y1, style, "left column",
                                     report=report)
        changes.extend(ch)
        if b_blk is not None:
            pb, b_prep, ch = _flow_fit(d, p, river, [b_blk], bx0 + 8,
                                       bx1 - 8, by0, by1, style,
                                       "behavior", behavior=True,
                                       report=report)
            changes.extend(ch)
    else:
        pc = fit_pen(d, p, col_blocks, COL_Y1 - COL_Y0, col_avail, mode)
        col_prep, ch = prepare(d, pc, col_blocks, COL_Y1 - COL_Y0, col_avail,
                               style, "left column")
        changes.extend(ch)
        if b_blk is not None:
            pb = fit_pen(d, p, [b_blk], by1 - by0, beh_avail, mode)
            b_prep, ch = prepare(d, pb, [b_blk], by1 - by0, beh_avail,
                                 style, "behavior")
            changes.extend(ch)

    if vision:
        assert river is not None
        wk_base = img if (backing and paper is not None) else None
        wk_paper = paper if (backing and paper is not None) else None
        # Deterministic emission order (top-to-bottom, left-to-right);
        # boxes are disjoint so order cannot affect pixels.
        for bi in sorted(v_pens, key=lambda i: (v_boxes[i]["bbox"][1],
                                                v_boxes[i]["bbox"][0])):
            x0n, y0n, x1n, y1n = v_boxes[bi]["bbox"]
            river.lead_ref = v_pens[bi].lead
            wl = FlowWriter(d, river, v_pens[bi], x0n * W, x1n * W,
                            y0n * H, y1n * H, base=wk_base, paper=wk_paper)
            draw_left_flow(wl, v_prepped[bi])
    elif flow:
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
