"""Vision-guided layout (wave-6.5, owner ruling 2026-10-09).

Zone boxes for the lettered segments are PROPOSED by the vision model
looking at the fully-composed, not-yet-lettered plate (hero + studies +
title + scale + stamps), then DISPOSED by deterministic machinery:

  1. PROPOSE  — one locked-schema call: boxes with normalized [x0,y0,
     x1,y1] and a segment list each. PURE OPEN stance (owner ruling: no
     canon prior — the model picks wherever it judges best this roll).
     Boxes may STACK segments (owner ruling); they stack in grammar
     order (measurements, habitat, field_marks, behavior).
  2. VALIDATE — hard geometric checks: segment partition, bounds/page
     margin, minimum sizes, mutual disjointness, zero overlap with the
     immovable chrome (title band, dual scale + caption, both studies,
     stamp grid). Violations come back as MEASURED counter-examples.
  3. CERTIFY  — each box is certified by the dry-run flow simulation
     (compose._flow_fit: largest pen whose sim clears the box floor;
     escalating reword salvage). The model cannot claim a box the
     corridor cannot carry.
  Exhaustion = Overflow. There is DELIBERATELY NO FALLBACK TO A FIXED
  LAYOUT (owner ruling 2026-10-09: the vision pass is a hard
  dependency; the plate never ships on a layout it did not earn —
  silence is a data error).

Determinism / audit (same doctrine as the reword cache): the accepted
proposal is cached at artifacts/layout-cache/<key>.json, keyed by a
downsampled hash of the lettering canvas + the segment set — a cache
hit skips the model entirely, so double runs are byte-identical and
offline (commit the cache file to make goldens reproducible). Every
round (draft, validation, certification verdict) is journaled under
artifacts/layout-log/ (D-022).

Operator hatch (env): PLATE_LAYOUT_OFFLINE=1 — refuse model calls; a
miss raises instead of guessing. Endpoint knobs follow the reword
module (IBF_EVAL_BASE_URL / IBF_EVAL_CHAT_MODEL / IBF_EVAL_TOKEN).
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import re
import time
import urllib.request

from PIL import Image, ImageDraw

from . import reword  # endpoint knobs + journal/cache idioms
from .constants import (HEAD_BOX, H, STAMP_ZONE, STYLES, W, WING_BOX)
from .fonts import Pen
from .text_panels import _block_lines, Overflow

MAX_ROUNDS = 5

# Grammar order for stacked boxes.
SEGMENT_ORDER = ["measurements", "habitat", "field_marks", "behavior"]

# Immutable chrome the validator keeps boxes OUT of (plate px). The
# title rect matches the hero-gen TITLE_MASK_BOX; the scale rect covers
# the "BODY LENGTH" caption through the dual ruler.
TITLE_RECT = (400, 0, 1360, 300)
SCALE_RECT = (0.820 * W, 0.105 * H, 0.995 * W, 0.820 * H)
RESERVED: dict[str, tuple] = {
    "title band": TITLE_RECT,
    "scale+ruler": SCALE_RECT,
    "wing study": WING_BOX,
    "head study": HEAD_BOX,
    "stamp grid": STAMP_ZONE,
}
PAGE_MW, PAGE_MH = 0.012 * W, 0.015 * H   # boxes must clear the page edge
MIN_W, MIN_H = 0.16 * W, 0.030 * H        # coarse floors; the SIM
                                          # certifies real content fit
BOX_OVERLAP_TOL = 0.02                    # text boxes may kiss by 2% area

# Ink dominance gate (calibrated 2026-10-09 on the pilot canvas,
# darkness>60 i.e. luma<195): the canonical left column measures 0.00,
# the grazing behavior box 0.23 (proven carryable by the sim), the
# hero/branch mass 0.30-0.59. Boxes above the cap are dead on arrival
# (the corridor router cannot lace lines through dominant ink), so they
# are rejected cheaply here instead of burning a certify round. Sparse
# grazing (<= cap) still advances to the sim, which disposes per-line.
INK_DARK = 60
INK_FRAC_CAP = 0.35


def _ink_fraction(canvas: Image.Image, bbox) -> float:
    """Share of a box's area covered by painted ink (darkness>INK_DARK),
    measured on the model canvas."""
    d = canvas.crop((int(bbox[0]*W), int(bbox[1]*H),
                     int(bbox[2]*W), int(bbox[3]*H))).convert("L")
    hist = d.histogram()
    tot = sum(hist)
    return sum(hist[:256 - INK_DARK]) / tot if tot else 0.0


def _ink_label(fr: float) -> str:
    tag = "OVER the cap" if fr > INK_FRAC_CAP else "under the cap"
    return f"{fr:.0%} painted ink ({tag})"


# --------------------------------------------------------------------------
# Content bulk — MEASURED, not impressed (wave-6.5 rounds 1-3 lesson: the
# model sized field_marks at ~40% of the height its text needs because the
# prompt only said "the tallest block")
# --------------------------------------------------------------------------

REFERENCE_W = 600.0  # px box width the line counts are quoted at


def _section_lines(blocks_by_seg: dict[str, dict], style: str) -> dict[str, int]:
    """Drawer-exact full-size line counts per segment at REFERENCE_W px
    (text_panels._block_lines mirrors the emitters, Pen @1.0). Species-
    neutral: recomputed from THIS profile's text on every plate."""
    d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    pen = Pen(STYLES[style])
    return {seg: max(1, int(round(_block_lines(d, pen, blk, REFERENCE_W))))
            for seg, blk in blocks_by_seg.items()}


_SEGMENT_BLURB = {
    "measurements": "three short label rows",
    "habitat": "one paragraph",
    "field_marks": "one heading plus ~6 bullets; the tallest block",
    "behavior": "one short paragraph",
}


def _build_prompt(est: dict[str, int], style: str, free: list[tuple] = ()) -> str:
    per_line = STYLES[style]["lead"] / H  # plate-height per full-size line
    segs = "\n".join(
        f"  {s} — {est[s]} lines (at full-size lettering, in a "
        f"600px-wide box; {_SEGMENT_BLURB[s]})"
        for s in SEGMENT_ORDER if s in est)
    areas = "".join(
        f"  [{a[0]:.2f}, {a[1]:.2f}, {a[2]:.2f}, {a[3]:.2f}] - {(a[2] - a[0]) * W:.0f}px wide, "
        f"{int((a[3] - a[1]) / per_line)} full-size lines\n" for a in free)
    return (
        "This is an e-ink bird field-guide plate, fully composed EXCEPT its "
        "lettered text panels. Immovable chrome you must NOT cover: the "
        "title block (top centre), the BODY LENGTH scale (right side), the "
        "two photographic studies (bottom), the stamp marks (bottom right). "
        "The painted bird and branches are ink: the lettering engine routes "
        "lines around ink INSIDE your boxes, but do not build most of a box "
        "over solid ink — choose genuinely free paper.\n"
        "Assign every one of these text segments to a box. Segments may "
        "SHARE a box (they then stack in this grammar order: measurements, "
        "habitat, field_marks, behavior).\n"
        f"CONTENT BULK, MEASURED — one full-size line = {per_line:.3f} of "
        f"plate height (plate = 1760x2368px, so 600px wide = 0.34 of "
        f"plate width):\n{segs}\n"
        f"Sizing rule: in a box W px wide, a segment's line count grows "
        "~600/W-fold (narrower boxes wrap more). The lettering engine may "
        "shrink to ~0.72 scale, but shrunken text takes nearly the same "
        f"TOTAL height — size boxes for the FULL-SIZE counts plus "
        "headroom. A box one line short FAILS: if a box stacks several "
        "segments, its height must cover their SUMMED lines.\n"
        "Where the chrome is, as [x0, y0, x1, y1]: "
        + "; ".join(f"{name} [{r[0] / W:.2f}, {r[1] / H:.2f}, {r[2] / W:.2f}, {r[3] / H:.2f}]"
                    for name, r in (("title", TITLE_RECT), ("scale", SCALE_RECT),
                                    ("wing study", WING_BOX), ("head study", HEAD_BOX)))
        + ".\n"
        + (f"EMPTY PAPER, MEASURED (use these; a box may also graze the painting's edge):\n{areas}"
           if areas else "")
        + "Rules: coordinates NORMALIZED to the full plate, [x0, y0, x1, y1], "
        "x1>x0 and y1>y0; every segment appears in exactly ONE box; boxes "
        "must not overlap each other; boxes must stay inside the page "
        "margin; balance the finished composition.\n"
        "Answer with the JSON object only.")

SCHEMA = {
    "name": "plate_text_zones",
    "schema": {
        "type": "object",
        "properties": {
            "boxes": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "bbox": {"type": "array", "items": {"type": "number"},
                                 "minItems": 4, "maxItems": 4},
                        "segments": {"type": "array", "items": {"type": "string"}},
                    },
                    "required": ["bbox", "segments"],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["boxes"],
        "additionalProperties": False,
    },
}

# --------------------------------------------------------------------------
# Round 1: propose
# --------------------------------------------------------------------------

def _canvas_b64(canvas: Image.Image, max_side: int = 1024) -> str:
    im = canvas.convert("RGB")
    im = im.resize((max_side, int(max_side * im.height / im.width)))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=88)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _llm(canvas: Image.Image, ctx: str | None,
         prompt: str) -> tuple[str | None, str]:
    """Returns (raw_content, diag). One locked-schema vision call."""
    if ctx:
        prompt += ("\n\nYOUR PREVIOUS PROPOSAL WAS REJECTED because: "
                   + ctx + "\nAddress each point specifically and "
                   "propose again. Keep the boxes that were not named "
                   "as they are, unless you must move them to make room.\n")
    payload = {
        "model": reword.MODEL,
        "messages": [{"role": "user", "content": [
            {"type": "image_url",
             "image_url": {"url":
                           "data:image/jpeg;base64," + _canvas_b64(canvas)}},
            {"type": "text", "text": prompt},
        ]}],
        "max_tokens": 8000,  # wave-6.4 hard-won: 'low' thinking burns a
                             # fat tail (4000 starved the content to
                             # finish='length'; reword settled on 8000)
        "reasoning_effort": "low",
        "response_format": {"type": "json_schema", "json_schema": SCHEMA},
    }
    req = urllib.request.Request(
        reword.BASE_URL + "/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": reword.AUTH})
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            body = json.load(r)
    except Exception as e:
        return None, f"call failed: {type(e).__name__}: {e}"
    ch = body["choices"][0]
    content = (ch.get("message", {}).get("content") or "").strip()
    if not content:
        det = (body.get("usage")
               or {}).get("completion_tokens_details", {})
        return None, (f"empty model content (finish="
                      f"{ch.get('finish_reason')!r}, "
                      f"reasoning_tokens={det.get('reasoning_tokens')})")
    return content, ""


def _extract_boxes(raw: str) -> list[dict]:
    t = re.sub(r"^```(?:json)?\s*", "", raw.strip())
    t = re.sub(r"\s*```$", "", t)
    start = t.find("{")
    if start < 0:
        raise ValueError("no JSON object in model output")
    obj, _ = json.JSONDecoder().raw_decode(t[start:])
    boxes = obj.get("boxes")
    if not isinstance(boxes, list) or not boxes:
        raise ValueError("'boxes' must be a non-empty array")
    return boxes


# --------------------------------------------------------------------------
# Round 2: validate (deterministic, measured)
# --------------------------------------------------------------------------

def _inter(a, b) -> float:
    return (max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
            * max(0.0, min(a[3], b[3]) - max(a[1], b[1])))


def _area(b) -> float:
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def validate(boxes_raw: list[dict], segments: list[str],
             canvas: Image.Image | None = None) -> tuple[list[dict], list[str]]:
    """Returns (normalized boxes with segments, measured errors).

    With `canvas` (the model canvas) supplied, the ink-dominance gate
    also fires: a box mostly covered by the painting is rejected with
    its measured ink share, giving the critique loop plate-level,
    actionable evidence."""
    errs: list[str] = []
    out: list[dict] = []
    seen: list[str] = []
    for i, b in enumerate(boxes_raw):
        try:
            bbox = [float(v) for v in b["bbox"]]
            segs = [s for s in b["segments"] if s in SEGMENT_ORDER]
        except (KeyError, TypeError, ValueError) as e:
            errs.append(f"box {i}: malformed entry ({e})")
            continue
        x0, y0, x1, y1 = bbox
        for v, nm in zip(bbox, "xyXY"):
            if not (0.0 <= v <= 1.0):
                errs.append(f"box {i}: coordinate {nm}={v} outside [0,1]")
        if not (x1 > x0 and y1 > y0):
            errs.append(f"box {i}: degenerate bbox {bbox}")
        if x1 - x0 < MIN_W / W:
            errs.append(f"box {i}: too narrow ({(x1-x0):.2f} < {MIN_W/W:.2f})")
        if y1 - y0 < MIN_H / H:
            errs.append(f"box {i}: too short ({(y1-y0):.2f} < {MIN_H/H:.2f})")
        if x0 < PAGE_MW / W or y0 < PAGE_MH / H or \
                x1 > 1 - PAGE_MW / W or y1 > 1 - PAGE_MH / H:
            errs.append(f"box {i}: crosses the page margin {[round(v,3) for v in bbox]}")
        if canvas is not None and x1 > x0 and y1 > y0 and \
                0.0 <= min(x0, y0) and max(x1, y1) <= 1.0:
            fr = _ink_fraction(canvas, bbox)
            if fr > INK_FRAC_CAP:
                errs.append(
                    f"box {i}: {fr:.0%} of its area is PAINTED INK "
                    f"(cap {INK_FRAC_CAP:.0%}) — the lettering engine "
                    f"routes around sparse ink, it cannot lace lines "
                    f"through the painting; move the box to free paper")
        for s in b.get("segments", []):
            if s not in SEGMENT_ORDER:
                errs.append(f"box {i}: unknown segment {s!r}")
        out.append({"bbox": [x0, y0, x1, y1], "segments": segs})
        seen.extend(segs)
    dup = sorted({s for s in seen if seen.count(s) > 1})
    missing = sorted(set(segments) - set(seen))
    if dup:
        errs.append(f"segment(s) in more than one box: {dup}")
    if missing:
        errs.append(f"segment(s) unassigned: {missing}")
    for i in range(len(out)):
        for j in range(i + 1, len(out)):
            ia = _inter(out[i]["bbox"], out[j]["bbox"])
            if ia > BOX_OVERLAP_TOL * min(_area(out[i]["bbox"]),
                                          _area(out[j]["bbox"])):
                errs.append(f"boxes {i} and {j} overlap by "
                            f"{ia/_area(out[i]['bbox']):.2f} of the smaller")
        rb = out[i]["bbox"]
        rx = (rb[0]*W, rb[1]*H, rb[2]*W, rb[3]*H)
        for name, rc in RESERVED.items():
            ov = _inter(rx, rc)
            if ov > 0:
                errs.append(f"box {i} covers the {name} by "
                            f"{ov / max(1e-9, _area(rx)):.2f} of its "
                            f"area — that chrome is immovable")
    return out, errs


# --------------------------------------------------------------------------
# Bookkeeping
# --------------------------------------------------------------------------

def free_areas(canvas: Image.Image, count: int = 6) -> list[tuple]:
    """The largest separate rectangles of empty paper, normalized, biggest first."""
    cols, rows = 44, 59
    dark = canvas.convert("L").point(lambda v: 255 if v < 255 - INK_DARK else 0)
    ink = dark.resize((cols, rows), Image.BOX).load()
    free = [[ink[x, y] <= 5 for x in range(cols)] for y in range(rows)]
    for y in range(rows):
        for x in range(cols):
            cell = (x / cols * W, y / rows * H, (x + 1) / cols * W, (y + 1) / rows * H)
            if (cell[0] < PAGE_MW or cell[1] < PAGE_MH or cell[2] > W - PAGE_MW
                    or cell[3] > H - PAGE_MH
                    or any(_inter(cell, rect) > 0 for rect in RESERVED.values())):
                free[y][x] = False
    found = []
    while len(found) < count:
        best, height = (0,), [0] * cols
        for y in range(rows):
            height = [height[x] + 1 if free[y][x] else 0 for x in range(cols)]
            for x in range(cols):
                h, x1 = rows, x
                while x1 < cols and height[x1]:
                    h = min(h, height[x1])
                    x1 += 1
                    if (x1 - x) / cols >= MIN_W / W and h / rows >= 0.05:
                        best = max(best, ((x1 - x) * h, x, y + 1 - h, x1, y + 1))
        if not best[0]:
            break
        _, x0, y0, x1, y1 = best
        found.append((x0 / cols, y0 / rows, x1 / cols, y1 / rows))
        for y in range(y0, y1):
            free[y][x0:x1] = [False] * (x1 - x0)
    return found


def tidy(boxes_raw: list[dict], canvas: Image.Image) -> list[dict]:
    """The model's boxes with small slips repaired: trimmed out of the margin and
    the chrome (losing at most a third), then grown down into empty paper."""
    boxes = []
    for b in boxes_raw:
        try:
            x0, y0, x1, y1 = (float(v) for v in b["bbox"])
        except (KeyError, TypeError, ValueError):
            return boxes_raw  # validate() reports it
        x0, y0 = max(x0, 1.01 * PAGE_MW / W), max(y0, 1.01 * PAGE_MH / H)
        x1, y1 = min(x1, 1 - 1.01 * PAGE_MW / W), min(y1, 1 - 1.01 * PAGE_MH / H)
        for r in RESERVED.values():
            r = (r[0] / W, r[1] / H, r[2] / W, r[3] / H)
            box = (x0, y0, x1, y1)
            if x1 <= x0 or y1 <= y0 or _inter(box, r) <= 0:
                continue
            e = 0.002
            cut = max(((x0, y0, r[0] - e, y1), (r[2] + e, y0, x1, y1),
                       (x0, y0, x1, r[1] - e), (x0, r[3] + e, x1, y1)),
                      key=lambda c: max(0, c[2] - c[0]) * max(0, c[3] - c[1]))
            if cut[2] > cut[0] and cut[3] > cut[1] and _area(cut) >= 0.66 * _area(box):
                x0, y0, x1, y1 = cut
        boxes.append({**b, "bbox": [x0, y0, x1, y1]})
    rects = [(r[0] / W, r[1] / H, r[2] / W, r[3] / H) for r in RESERVED.values()]
    for i, b in enumerate(boxes):
        x0, y0, x1, y1 = b["bbox"]
        others = rects + [o["bbox"] for j, o in enumerate(boxes) if j != i]
        while x1 > x0 and y1 > y0 and y1 + 0.01 < 1 - 1.01 * PAGE_MH / H:
            strip = (x0, y1, x1, y1 + 0.01)
            near = (x0, y1, x1, y1 + 0.02)  # leave a gap above the next thing
            if any(_inter(near, o) > 0 for o in others) or _ink_fraction(canvas, strip) > 0.01:
                break
            y1 += 0.01
        b["bbox"] = [x0, y0, x1, y1]
    return boxes


def _cache_key(canvas: Image.Image, segments: list[str]) -> str:
    im = canvas.convert("L").resize((256, int(256 * canvas.height /
                                             canvas.width)))
    raw = im.tobytes() + ("|" + "+".join(sorted(segments))).encode()
    return hashlib.sha256(raw).hexdigest()


def _log_entry(key: str, entry: dict) -> None:
    reword.LAYOUT_LOG_DIR.mkdir(parents=True, exist_ok=True)
    p = reword.LAYOUT_LOG_DIR / f"{key}.json"
    log = json.loads(p.read_text()) if p.exists() else {"key": key,
                                                       "rounds": []}
    log["rounds"].append(entry)
    p.write_text(json.dumps(log, indent=1, ensure_ascii=False))


# --------------------------------------------------------------------------
# Orchestration
# --------------------------------------------------------------------------

def certify_boxes(d, river, boxes: list[dict],
                  blocks_by_seg: dict[str, dict], style: str,
                  base_pen, flow_fit, report: dict | None = None
                  ) -> tuple[dict, dict, list[dict]]:
    """Certify every validated box against the real river via `flow_fit`
    (compose._flow_fit: sim scan + escalating reword salvage). Returns
    (pens, prepped, changes) keyed by box index. Raises Overflow with
    box-identified evidence on the first failure."""
    pens: dict[int, object] = {}
    prepped: dict[int, list[dict]] = {}
    changes: list[dict] = []
    for bi, bx in enumerate(boxes):
        segs = [s for s in SEGMENT_ORDER if s in bx["segments"]]
        blks = [blocks_by_seg[s] for s in segs]
        x0, y0, x1, y1 = (bx["bbox"][0]*W, bx["bbox"][1]*H,
                          bx["bbox"][2]*W, bx["bbox"][3]*H)
        pen, prep, ch = flow_fit(d, base_pen, river, blks, x0, x1, y0,
                                 y1, style, f"box{bi}({'/'.join(segs)})",
                                 report=report)
        pens[bi], prepped[bi] = pen, prep
        changes += ch
    return pens, prepped, changes


def decide_layout(d, river, blocks_by_seg: dict[str, dict],
                  style: str, canvas_for_model: Image.Image, base_pen,
                  flow_fit, report: dict | None = None,
                  ) -> tuple[list[dict], dict, dict, list[dict], dict]:
    """Runs propose -> validate -> certify, max MAX_ROUNDS.

    `flow_fit` is compose._flow_fit (dependency-injected: the sim +
    salvage machinery lives in compose and needs no import cycle here);
    `base_pen` (the scale-1.0 Pen) seeds each per-box fit scan.
    `canvas_for_model` is the pre-text composite INCLUDING the fixed
    chrome the model must respect (title + scale drawn on a copy).
    Returns (boxes_norm, pens, prepped, changes, meta); raises Overflow
    when all rounds are exhausted (NO fixed-layout fallback — owner
    ruling). `pens`/`prepped` map box-index -> (Pen, prepared blocks)."""
    segments = sorted(blocks_by_seg, key=SEGMENT_ORDER.index)
    key = _cache_key(canvas_for_model, segments)
    cache_p = reword.LAYOUT_CACHE_DIR / f"{key}.json"
    if cache_p.exists():
        try:
            cached = json.loads(cache_p.read_text())
            boxes, verrs = validate(cached["boxes"], segments, canvas_for_model)
            if not verrs:
                pens, prepped, changes = certify_boxes(
                    d, river, boxes, blocks_by_seg, style, base_pen,
                    flow_fit, report=report)
                meta = {"rounds": 0, "source": f"cache:{key[:12]}"}
                if report is not None:
                    report["layout"] = {"boxes": boxes, **meta}
                return boxes, pens, prepped, changes, meta
        except (json.JSONDecodeError, KeyError, TypeError, ValueError):
            pass  # corrupt cache -> re-propose
    if os.environ.get("PLATE_LAYOUT_OFFLINE") == "1":
        raise Overflow(
            "vision layout disabled (PLATE_LAYOUT_OFFLINE=1) and no "
            "usable cached proposal for this canvas")

    ctx: str | None = None
    est = _section_lines(blocks_by_seg, style)
    prompt = _build_prompt(est, style, free_areas(canvas_for_model))
    boxes_raw = None
    for rnd in range(1, MAX_ROUNDS + 1):
        t0 = time.monotonic()
        if ctx and boxes_raw:
            ctx += f"\nThat proposal was: {json.dumps(boxes_raw)}"
        boxes_raw = None
        try:
            raw, diag = _llm(canvas_for_model, ctx, prompt)
        except (AttributeError, IndexError, KeyError, TypeError) as e:
            raw, diag = None, f"unusable model reply: {type(e).__name__}: {e}"
        round_rec = {"round": rnd, "elapsed_s": round(time.monotonic() - t0, 1),
                     "diag": diag, "raw": (raw or "")[:1200]}
        try:
            boxes_raw = tidy(_extract_boxes(raw or ""), canvas_for_model)
        except Exception as e:
            round_rec["verdict"] = f"parse: {e}"
            _log_entry(key, round_rec)
            bits = [f"your reply was not a parsable JSON object ({e})"]
            if diag:
                bits.append(diag)
            ctx = " ".join(bits)
            continue
        round_rec["boxes"] = boxes_raw  # journalled on EVERY rejected round
        boxes, verrs = validate(boxes_raw, segments, canvas_for_model)
        if verrs:
            round_rec["verdict"] = "validation: " + "; ".join(verrs)
            _log_entry(key, round_rec)
            bits = list(verrs)
            if diag:
                bits.append(diag)
            ctx = "; ".join(bits)
            continue
        try:
            pens, prepped, changes = certify_boxes(
                d, river, boxes, blocks_by_seg, style, base_pen, flow_fit,
                report=report)
        except Overflow as e:
            # Translate sim internals into plate-level evidence the
            # model can act on: WHICH box (coordinates + measured ink)
            # and WHY (ink-blocked vs too-small).
            msg = str(e)
            notes = []
            for mm in sorted({int(m) for m in re.findall(r"box(\d+)\(", msg)}):
                if mm < len(boxes):
                    bb = boxes[mm]["bbox"]
                    fr = _ink_fraction(canvas_for_model, bb)
                    mf = re.search(
                        r"cursor ([\d.]+) vs floor ([\d.]+)", msg)
                    sc_m = re.search(r"scale ([\d.]+)", msg)
                    dp_m = re.search(r"last deficit (\d+)", msg)
                    if mf:
                        cur, flr = float(mf.group(1)), float(mf.group(2))
                        if cur < 0.6 * flr:
                            why = ("the routing stopped EARLY (solid ink "
                                   "blocking the corridor) — relocate to "
                                   "free paper")
                        else:
                            why = ("the content outgrew the box even "
                                   "reworded")
                            if sc_m and dp_m:
                                lead_n = (STYLES[style]["lead"]
                                           * float(sc_m.group(1)))
                                fit_lines = int((flr - bb[1] * H) / lead_n)
                                need_lines = (fit_lines + int(dp_m.group(1))
                                              + 1)
                                need_h = need_lines * lead_n / H
                                why += (f" — ~{fit_lines} line(s) fit in "
                                        f"your {int((bb[3]-bb[1])*H)}px-tall "
                                        f"box and {dp_m.group(1)} more "
                                        f"were still owed: grow it to at "
                                        f"least {need_h:.2f} of plate "
                                        f"height, or move segments out of "
                                        f"it")
                    else:
                        why = "the dry-run routing could not carry it"
                    notes.append(f"box {mm} at [{bb[0]:.2f},{bb[1]:.2f} "
                                 f"- {bb[2]:.2f},{bb[3]:.2f}] "
                                 f"({_ink_label(fr)}) — {why}")
            detail = "; ".join(notes) if notes else msg[:200]
            round_rec["verdict"] = f"certify: {msg[:400]}"
            _log_entry(key, round_rec)
            ctx = ("certification failed: " + detail +
                   " — fix exactly these points and propose again.")
            continue
        round_rec["verdict"] = "ACCEPTED"
        round_rec["boxes"] = boxes
        _log_entry(key, round_rec)
        reword.LAYOUT_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache_p.write_text(json.dumps(
            {"key": key, "boxes": boxes, "segments": segments,
             "approved_round": rnd, "ts": int(time.time())},
            indent=1, ensure_ascii=False))
        meta = {"rounds": rnd, "source": f"model:{rnd}", "key": key[:12]}
        if report is not None:
            report["layout"] = {"boxes": boxes, **meta}
        return boxes, pens, prepped, changes, meta

    last = (ctx or "unknown").strip()
    _log_entry(key, {"round": "exhausted", "verdict": "Overflow",
                     "last_ctx": last})
    raise Overflow(
        f"vision layout exhausted {MAX_ROUNDS} propose/validate/certify "
        f"rounds with no passing layout (last evidence: {last[:400]}) — "
        "no fixed-layout fallback by design (owner ruling 2026-10-09)")
