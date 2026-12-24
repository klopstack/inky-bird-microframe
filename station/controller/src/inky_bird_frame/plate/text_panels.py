"""Plate text panels — wave-5.2 grammar (owner revision 2026-10-06).

Zones:
  left column (COL_*):  measurements block / Habitat / Field marks
  behavior (BEHAVIOR_BOX): top-right, flows around the hero

Rules implemented here (owner specs, 2026-10-06):
  * inter-SECTION breathing room is at least 1.5 line heights
    (SECTION_GAP_LINES);
  * a section that will not fit its remaining budget is REWORDED BY THE
    LANGUAGE MODEL (reword.fit_text) — never mechanically trimmed, never
    ellipsized ("no ellipsis");
  * species generality: sections absent from the profile are skipped
    (D-024). All text originates in the validated profile.
"""
from __future__ import annotations

import copy
import math

from PIL import Image, ImageDraw, ImageFilter

from . import reword
from .constants import (BEHAVIOR_BOX, COL_X0, COL_X1, COL_Y0, COL_Y1,
                        CREAM_INK, INK)
from .fonts import Pen, wrap
from .layout import River

# Breathing room BETWEEN SECTIONS, in line-height multiples (owner: "at
# least 1.5 line spacing between sections"). Lines WITHIN a section use
# 1.0 lead as usual.
SECTION_GAP_LINES = 1.5
FIT_MIN_SCALE = 0.72
FIT_STEP = 0.04


class Overflow(Exception):
    """Plate content cannot fit and rewording could not salvage it."""


def left_blocks(profile: dict) -> list[dict]:
    """Left-column sections in grammar order:
    measurements (one block of three label rows) / Habitat / Field marks.
    Absent sections are skipped (species generality, D-024)."""
    m = profile["measurements"]
    blocks = [{
        "kind": "measurements",
        "rows": [["Length", m["length"]],
                 ["Wingspan", m["wingspan"]],
                 ["Weight", m["weight"]]],
    }]
    if profile.get("habitat"):
        blocks.append({"kind": "para", "label": "Habitat",
                       "value": profile["habitat"]})
    if profile.get("field_marks"):
        blocks.append({"kind": "bullets", "label": "Field marks",
                       "items": list(profile["field_marks"])})
    return blocks


def behavior_block(profile: dict) -> dict | None:
    """The top-right zone's single section (absent profile -> None)."""
    if profile.get("behavior"):
        return {"kind": "para", "label": "Behavior",
                "value": profile["behavior"]}
    return None


# --------------------------------------------------------------------------
# Dry-run metrics (mirrors the drawers EXACTLY so budgets agree with the
# rendered result)
# --------------------------------------------------------------------------

def _block_lines(d: ImageDraw.ImageDraw, p: Pen, blk: dict,
                 avail: float) -> float:
    """Lines a block occupies at width `avail` px (fractional: the
    bullets heading costs an extra 4 px, matching the static drawer).
    Row entries are [label, value] or [label, value, status]."""
    fval, flab = p.f("reg", "val"), p.f("bold", "lab")
    n = 0.0
    if blk["kind"] == "measurements":
        for row in blk["rows"]:
            lw = d.textlength(row[0] + ": ", font=flab)
            n += max(1, len(wrap(d, row[1], fval, avail - lw - 8)))
    elif blk["kind"] == "para":
        n += 1 + max(1, len(wrap(d, blk["value"], fval, avail)))
    else:  # bullets
        n += 1 + 4 / p.lead
        for item in blk["items"]:
            n += max(1, len(wrap(d, item, fval, avail - 36)))
    return n


def _total_lines(d: ImageDraw.ImageDraw, p: Pen, blocks: list[dict],
                 avail: float) -> float:
    return (sum(_block_lines(d, p, b, avail) for b in blocks)
            + SECTION_GAP_LINES * max(0, len(blocks) - 1))


def fit_pen(d: ImageDraw.ImageDraw, base: Pen, blocks: list[dict],
            budget_px: float, avail_px: float,
            mode: str = "static") -> Pen:
    """Largest scale in [FIT_MIN_SCALE, 1.0] whose AS-WRITTEN dry-run fits
    budget_px (flow mode reserves 60 px of descent headroom). Deterministic
    linear scan — species-neutral (D-024). Rewording (if any) happens AFTER
    the scale is chosen, on the chosen pen."""
    budget = budget_px - (60 if mode == "flow" else 0)
    for i in range(int(round((1.0 - FIT_MIN_SCALE) / FIT_STEP)) + 1):
        s = 1.0 - i * FIT_STEP
        pen = Pen(base.sc, scale=round(s, 2))
        if _total_lines(d, pen, blocks, avail_px) * pen.lead <= budget:
            return pen
    return Pen(base.sc, scale=FIT_MIN_SCALE)


# --------------------------------------------------------------------------
# Budget enforcement with LLM rewording (the "reword to fit" escape)
# --------------------------------------------------------------------------

def prepare(d: ImageDraw.ImageDraw, p: Pen, blocks: list[dict],
            budget_px: float, avail_px: float, style: str = "?",
            section: str = "left column") -> tuple[list[dict], list[dict]]:
    """Sequential dry-run: each block is offered the REMAINING line budget;
    any overlong unit (a measurement value / the paragraph / a bullet) is
    reworded by the model (reword.fit_text) to the available lines — no
    trimming, no ellipsis. Returns (new_blocks, changes); `changes` records
    section/before/after/status for the plate's audit file (D-022).
    Raises Overflow / RewordError rather than shipping truncated text."""
    out = copy.deepcopy(blocks)
    changes: list[dict] = []
    fval, flab = p.f("reg", "val"), p.f("bold", "lab")
    spent = 0.0
    total_budget = budget_px / p.lead

    def reword_unit(unit: str, label: str, mw: float) -> tuple[str, str]:
        need = max(1, len(wrap(d, unit, fval, mw)))
        room = total_budget - spent
        if need <= room:
            return unit, "as-written"
        nl, st = reword.fit_text(unit, label=label, d=d, ft=fval,
                                 max_w=mw, max_lines=max(1, int(room)),
                                 style=style, face_pt=p.sizes["val"])
        return nl, st

    for bi, blk in enumerate(out):
        tag = f"{section}/{blk.get('label') or blk['kind']}"
        if blk["kind"] == "measurements":
            new_rows = []
            for row in blk["rows"]:
                lw = d.textlength(row[0] + ": ", font=flab)
                if total_budget - spent < 1.5:
                    raise Overflow(f"{tag}/{row[0]}: no budget left "
                                   f"(spent {spent:.1f} of "
                                   f"{total_budget:.1f} lines)")
                nv, st = reword_unit(row[1], row[0], avail_px - lw - 8)
                if st != "as-written":
                    changes.append({"section": f"{tag}/{row[0]}",
                                    "before": row[1], "after": nv,
                                    "status": st})
                new_rows.append([row[0], nv, st])
                spent += max(1, len(wrap(d, nv, fval, avail_px - lw - 8)))
            blk["rows"] = new_rows
        elif blk["kind"] == "para":
            if total_budget - spent < 2.5:
                raise Overflow(f"{tag}: no budget left (spent {spent:.1f} "
                               f"of {total_budget:.1f} lines)")
            nv, st = reword_unit(blk["value"], blk["label"], avail_px)
            if st != "as-written":
                changes.append({"section": tag, "before": blk["value"],
                                "after": nv, "status": st})
            blk["value"] = nv
            spent += 1 + max(1, len(wrap(d, nv, fval, avail_px)))
        else:  # bullets
            if total_budget - spent < 2.0:
                raise Overflow(f"{tag}: no budget left for heading "
                               f"(spent {spent:.1f} of "
                               f"{total_budget:.1f} lines)")
            spent += 1 + 4 / p.lead
            new_items = []
            for item in blk["items"]:
                mv = avail_px - 36
                if total_budget - spent < 1.0:
                    raise Overflow(f"{tag}: no budget left for a bullet "
                                   f"(spent {spent:.1f} of "
                                   f"{total_budget:.1f} lines)")
                nv, st = reword_unit(item, "Field mark", mv)
                if st != "as-written":
                    changes.append({"section": tag, "before": item,
                                    "after": nv, "status": st})
                new_items.append(nv)
                spent += max(1, len(wrap(d, nv, fval, mv)))
            blk["items"] = new_items
        if bi < len(out) - 1:
            spent += SECTION_GAP_LINES
    # Final guard against float drift / wrap discrepancies:
    if _total_lines(d, p, out, avail_px) * p.lead > budget_px + 1.0:
        raise Overflow(f"{section}: prepared content still over budget "
                       f"({_total_lines(d, p, out, avail_px) * p.lead:.0f} "
                       f">{budget_px:.0f} px)")
    return out, changes


def salvage_fit(d: ImageDraw.ImageDraw, p: Pen, blocks: list[dict],
                max_w: float, deficit_lines: float, style: str,
                section: str = "zone", zone_sim=None, salt: str = "",
                phys_lines: float | None = None) -> tuple[list[dict],
                                                         list[dict]]:
    """Flow-mode salvage (wave-6.4): the dry-run flow proved the zone
    overflows its floor EVEN AT THE MINIMUM PEN, so the content itself
    must shrink. Compress the longest compressible UNITS — paragraph
    values, then bullet items, then measurement values (labels and
    headings are never reworded) — via reword.fit_text (numbers verbatim,
    no ellipsis, length floor 0.4x, cached + journaled) until the
    estimated line count at `max_w` drops by `deficit_lines`. Determinism:
    candidate order is by as-written line count, ties by block order.
    `zone_sim` (flow): the DRY-RUN-SIM oracle candidate_blocks -> bool;
    each reword candidate is embedded in the zone and re-certified by it
    (the static width/lines math only steers the prompt, since a flow
    corridor is heterogeneous). Returns (new_blocks, changes); the
    CALLER re-validates with a fresh dry-run (the estimate here is only
    a targeting aid). `phys_lines`: the real number of lead-lines the
    zone box can hold; caps the reword prompt budget so the model aims
    at geometry the box can physically carry, not wrap-counts at one
    narrow width (a 120-px-wide static estimate overstated what fits —
    2026-10-09 behavior salvage)."""
    out = copy.deepcopy(blocks)
    changes: list[dict] = []
    fval, flab = p.f("reg", "val"), p.f("bold", "lab")

    def _unit_lines(txt: str, w: float) -> int:
        return max(1, len(wrap(d, txt, fval, w)))

    # (lines_now, width, getter, setter, embed-factory, label-tag)
    # longest first. embed_factory(unit_value) -> (candidate_blocks)
    # swaps the candidate into a fresh deep copy of `out` for the sim.
    cands: list[list] = []

    def _swap_para(bi: int, v: str) -> list[dict]:
        t = copy.deepcopy(out)
        t[bi]["value"] = v
        return t

    def _swap_bullet(bi: int, ip: int, v: str) -> list[dict]:
        t = copy.deepcopy(out)
        t[bi]["items"][ip] = v
        return t

    def _swap_meas(bi: int, rp_: int, v: str) -> list[dict]:
        t = copy.deepcopy(out)
        t[bi]["rows"][rp_][1] = v
        return t

    for bi, blk in enumerate(out):
        if blk["kind"] == "para":
            w = max_w
            cands.append([_unit_lines(blk["value"], w), w,
                          lambda b=blk: b["value"],
                          lambda v, b=blk: b.update(value=v),
                          lambda v, i=bi: _swap_para(i, v),
                          f"{section}/{blk['label']}"])
        elif blk["kind"] == "bullets":
            w = max_w - 36
            for ip, item in enumerate(list(blk["items"])):
                cands.append([_unit_lines(item, w), w,
                              lambda b=blk, pp=ip: b["items"][pp],
                              lambda v, b=blk, pp=ip:
                              b["items"].__setitem__(pp, v),
                              lambda v, i=bi, ii=ip: _swap_bullet(i, ii, v),
                              f"{section}/{blk['label']}#{ip + 1}"])
        else:  # measurements
            for rp_, row in enumerate(list(blk["rows"])):
                lw = d.textlength(row[0] + ": ", font=flab)
                w = max_w - lw - 8
                cands.append([_unit_lines(row[1], w), w,
                              lambda b=blk, pp=rp_: b["rows"][pp][1],
                              lambda v, b=blk, pp=rp_:
                              b["rows"][pp].__setitem__(1, v),
                              lambda v, i=bi, rr=rp_: _swap_meas(i, rr, v),
                              f"{section}/{row[0]}"])
    cands.sort(key=lambda c: -c[0])

    # Sim-calibrated HARD character budget (flow zones): the longest
    # word-aligned PREFIX of the longest unit that the corridor
    # demonstrably carries — measured with the SAME oracle as
    # validation, so no optimism. Models cannot self-measure rendered
    # lines (observed: 190-char drafts against a ~150-char corridor);
    # steer with a measured number, not an analytic estimate.
    calib_target = None
    if zone_sim is not None and cands:
        _, _, get0, _, emb0, _ = cands[0]
        words = get0().split()
        best = 0
        for f10 in (9, 8, 7, 6, 5):
            n = max(3, int(len(words) * f10 / 10))
            if n >= len(words):
                continue
            probe = " ".join(words[:n])
            if probe and zone_sim(emb0(probe)):
                best = len(probe)
                break
        calib_target = max(20, best - 4) if best else None

    total = sum(_block_lines(d, p, b, max_w) for b in out)
    target = max(total - deficit_lines, 0.0)
    for lines_now, w, get, set, embedf, tag in cands:
        if total <= target:
            break
        if lines_now <= 1:
            continue  # nothing to compress
        cut = min(lines_now - 1, max(1, int(math.floor(total - target + 0.5))))
        mlines = lines_now - cut
        if phys_lines is not None:
            mlines = min(mlines, max(2, int(phys_lines)))
        unit = get()
        # Feasibility floor: reword can legally never go below 0.4x
        # characters (anti-collapse). A line budget below what THAT
        # implies at this width is an infeasible demand — skip the unit
        # instead of driving the model into a corner it cannot win
        # (wave-6.5: the lead correction made the fixed left column
        # under-capacious and an unfloored loop demanded 1 line from
        # Habitat). The caller re-sims and raises with evidence if the
        # deficit survives.
        if zone_sim is not None:
            cw = d.textlength("aaaaaaaaaa", font=fval) / 10
            cpl = max(8, int(w / cw))
            feas = max(2, math.ceil(0.4 * len(unit) / cpl))
            if mlines < feas:
                continue
        nv, st = reword.fit_text(unit, label=tag.split("/")[-1], d=d,
                                 ft=fval, max_w=w, max_lines=mlines,
                                 style=style, face_pt=p.sizes["val"],
                                 embed=(lambda cand, ef=embedf:
                                        zone_sim(ef(cand)))
                                 if zone_sim is not None else None,
                                 salt=salt, target_chars=calib_target)
        if st != "as-written":
            changes.append({"section": tag, "before": unit, "after": nv,
                            "status": st})
        set(nv)
        total = sum(_block_lines(d, p, b, max_w) for b in out)
    return out, changes


# --------------------------------------------------------------------------
# Drawers
# --------------------------------------------------------------------------

def draw_left_static(d: ImageDraw.ImageDraw, p: Pen,
                     blocks: list[dict]) -> None:
    x = COL_X0 + 16
    avail = COL_X1 - x - 16
    y = COL_Y0
    flab, fval, fhead = (p.f("bold", "lab"), p.f("reg", "val"),
                         p.f("bold", "head"))
    gap = SECTION_GAP_LINES * p.lead
    n = len(blocks)
    for i, blk in enumerate(blocks):
        if blk["kind"] == "measurements":
            for row in blk["rows"]:
                d.text((x, y), row[0] + ":", font=flab, fill=INK)
                lw = d.textlength(row[0] + ": ", font=flab)
                ly = y
                for ln in wrap(d, row[1], fval, avail - lw - 8):
                    d.text((x + lw + 8, ly), ln, font=fval, fill=INK)
                    ly += p.lead
                y = ly
        elif blk["kind"] == "para":
            d.text((x, y), blk["label"] + ":", font=fhead, fill=INK)
            y += p.lead
            for ln in wrap(d, blk["value"], fval, avail):
                d.text((x, y), ln, font=fval, fill=INK)
                y += p.lead
        else:  # bullets
            d.text((x, y), blk["label"] + ":", font=fhead, fill=INK)
            y += p.lead + 4
            for item in blk["items"]:
                lines = wrap(d, item, fval, avail - 36)
                d.text((x + 10, y), "\u2022", font=fval, fill=INK)
                d.text((x + 38, y), lines[0], font=fval, fill=INK)
                y += p.lead
                for ln in lines[1:]:
                    d.text((x + 38, y), ln, font=fval, fill=INK)
                    y += p.lead
        if i < n - 1:
            y += gap
    assert y <= COL_Y1 + 50, f"left column overflow: {y:.0f}/{COL_Y1:.0f}"


class FlowWriter:
    """River-bounded writer: text flows around the hero's dark ink within
    [x0,x1] x [y0,y1] (driver 1 of the flow grammar; bounds make the same
    engine serve the left column AND the top-right Behavior zone)."""

    def __init__(self, d: ImageDraw.ImageDraw, river: River, p: Pen,
                 x0: float, x1: float, y0: float, y1: float,
                 base: Image.Image | None = None,
                 paper: tuple[int, int, int] | None = None,
                 trace: list | None = None) -> None:
        self.d, self.river, self.p = d, river, p
        self.x0, self.x1, self.y0, self.y1 = x0, x1, y0, y1
        self.cursor = y0
        # wave-6 step-8 backing context (optional; static callers pass
        # none and the writer behaves exactly as wave-5 did)
        self.base, self.paper = base, paper
        # wave-6.4: optional per-block cursor trace (index, y_before,
        # y_after) for the dry-run flow simulator — dry callers pass a
        # list, production/emission passes none (zero behaviour change)
        self.trace = trace

    def emit(self, text: str, ft) -> None:
        """Place ONE line in the river. RAISES Overflow when no free run
        exists — wave-6: the old loop drew blindly at the last tried
        coordinate after 60 failed hops (the silent-overlap failure mode;
        silence is a data error, per the scale_bounds doctrine)."""
        d, r, p = self.d, self.river, self.p
        box_w = d.textlength(text, font=ft)
        px, py = self.x0, self.cursor
        cand: float | None = None
        for _ in range(60):
            cand = r.place(py, self.x0, self.x1, box_w)
            if cand is not None:
                px = cand
                break
            py += p.lead * 0.5
            if py > self.y1:
                raise Overflow(
                    f"flow corridor exhausted at y~{py:.0f} (zone floor "
                    f"{self.y1:.0f}); line {text[:32]!r}")
        if cand is None:
            raise Overflow(
                f"no free run wide enough for a {box_w:.0f}px line "
                f"{text[:32]!r} near y={self.cursor:.0f} in "
                f"x[{self.x0:.0f},{self.x1:.0f}]")
        self._back(px, py, box_w)
        ink = CREAM_INK if r.dark((px - 2, py - 4, px + box_w + 2,
                                   py + p.lead)) else INK
        d.text((px, py), text, font=ft, fill=ink)
        self.cursor = max(py, self.cursor) + p.lead

    def _back(self, x: float, y: float, w: float) -> None:
        """Feathered substrate-paper scrape UNDER one line (owner step 8,
        wave-6): the lettering sits on a clean scrap of the sheet even
        where washes or fringes bleed into the free run. No-op unless the
        writer was given backing context."""
        if self.base is None or self.paper is None:
            return
        p = self.p
        # Top overhang 2px (was 6, wave-6.5 defect fix 2026-10-09): the
        # feathered scrape must not reach UP into the line above's
        # descender zone — with leads below full line height the old 6px
        # overhang + sigma-6 blur washed out the bottom of every line
        # (the owner-visible "fade"). The 2px overhang stays below the
        # lead-buffer of >=3*SCALE px guaranteed by tests/
        # test_style_leads.py at every pen scale (min 2.16px @0.72).
        x0, y0 = max(0, int(x) - 8), max(0, int(y) - 2)
        x1 = min(self.base.width, int(x + w) + 8)
        y1 = min(self.base.height, int(y + p.lead) + 2)
        if x1 - x0 < 16 or y1 - y0 < 16:
            return
        m = Image.new("L", (x1 - x0, y1 - y0), 0)
        ImageDraw.Draw(m).rounded_rectangle(
            [5, 5, m.width - 6, m.height - 6], radius=12, fill=215)
        m = m.filter(ImageFilter.GaussianBlur(6))
        self.base.paste(Image.new("RGB", m.size, self.paper), (x0, y0), m)

    def words(self, ws: list[str], ft) -> None:
        d, r, p = self.d, self.river, self.p
        buf: list[str] = []
        for w in ws:
            trial = " ".join(buf + [w])
            avail = r.avail(self.cursor, self.x0, self.x1)
            while avail <= 0 and self.cursor < self.y1 + 40:
                self.cursor += p.lead * 0.5
                avail = r.avail(self.cursor, self.x0, self.x1)
            if d.textlength(trial, font=ft) <= avail:
                buf.append(w)
            else:
                if buf:
                    self.emit(" ".join(buf), ft)
                buf = [w]
        if buf:
            self.emit(" ".join(buf), ft)


def draw_left_flow(w: "FlowWriter", blocks: list[dict]) -> None:
    p = w.p
    fval, fhead = p.f("reg", "val"), p.f("bold", "head")
    gap = SECTION_GAP_LINES * p.lead
    n = len(blocks)
    for i, blk in enumerate(blocks):
        y_before = w.cursor if w.trace is not None else 0.0
        if blk["kind"] == "measurements":
            for row in blk["rows"]:
                w.emit(f"{row[0]}: {row[1]}", fval)
        elif blk["kind"] == "para":
            w.emit(blk["label"] + ":", fhead)
            w.words(blk["value"].split(), fval)
        else:  # bullets
            w.emit(blk["label"] + ":", fhead)
            for item in blk["items"]:
                ws = item.split()
                if ws:
                    ws[0] = "\u2022 " + ws[0]
                w.words(ws, fval)
        if i < n - 1:
            w.cursor += gap
        if w.trace is not None:
            w.trace.append((i, y_before, w.cursor))
    assert w.cursor <= w.y1 + 60, \
        f"flow overflow: {w.cursor:.0f}/{w.y1:.0f}"


def draw_behavior_flow(w: "FlowWriter", blk: dict) -> None:
    """Behavior section flowing around the hero inside BEHAVIOR_BOX."""
    fval, fhead = w.p.f("reg", "val"), w.p.f("bold", "head")
    y_before = w.cursor if w.trace is not None else 0.0
    w.emit(blk["label"] + ":", fhead)
    w.words(blk["value"].split(), fval)
    if w.trace is not None:
        w.trace.append((0, y_before, w.cursor))
    assert w.cursor <= w.y1 + 60, \
        f"behavior flow overflow: {w.cursor:.0f}/{w.y1:.0f}"


def draw_behavior_static(d: ImageDraw.ImageDraw, p: Pen, blk: dict,
                         box) -> None:
    x0, y0, x1, y1 = (int(v) for v in box)
    x, y = x0 + 8, y0
    avail = x1 - x - 8
    fval, fhead = p.f("reg", "val"), p.f("bold", "head")
    d.text((x, y), blk["label"] + ":", font=fhead, fill=INK)
    y += p.lead
    for ln in wrap(d, blk["value"], fval, avail):
        d.text((x, y), ln, font=fval, fill=INK)
        y += p.lead
    assert y <= y1 + 50, f"behavior overflow: {y:.0f}/{y1:.0f}"
