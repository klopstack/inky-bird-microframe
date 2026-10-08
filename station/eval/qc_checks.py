#!/usr/bin/env python3
"""Automatic post-generation QC preconditions (phase-3 gate ingredients).

Owner directive 2026-10-06: defect-catching must land AUTOMATIC, not via
human interventions. Layering, cheapest-first:

  1. border_ink       PIL-deterministic, zero model cost. Gross border
                      defects: heavy frames/leaks (dark_frac), broad dark
                      rings (ring_deficit), edge discontinuities
                      (edge_frac). GATED for studies (their contract
                      forbids any border ink); DESCRIPTIVE-only for
                      heroes — a legal paper-ground vignette + fiber grain
                      false-fires every gate (t13-hero-a measures
                      dark 0.63 / edge 0.79 on legitimate paper texture).
  2. artifact_probe   ONE Qwen3.8 vision call, temperature 0, strict JSON.
                      Catches what PIL provably cannot: hairline or
                      inset frames (rule-straight lines vs hand-drawn
                      strokes), registration/crop marks, halos, and ANY
                      spurious text (prompt-word bleed: "INSET:",
                      "BILL STUBTTT", full garbled prompt sentences).
                      SCOPE: raw generated assets. Never run on composed
                      plates — grammar text there is intentional, and
                      plate-level text correctness belongs to
                      review_plate.

Calibration record (limits stay traceable to evidence):
  flat studies:        dark 0.0, deficit <= 0.3, edge 0.0 (t13 grid, n=4)
  vignetted t12 study: caught by ground_flat (sigma 4.17); ring_deficit
                       only 0.8 — the two checks are complementary, not
                       redundant
  wing-a hairline frame: escaped EVERY tonal/gradient heuristic (frame ink
                       ~230 on a 232 ground) — owned by artifact_probe
  live proof:          wing-a text={"INSET:"} c=0.98; wing-b clean c=0.98;
                       head-a read FIVE garbled prompt fragments (c=1.0)
                       that human review had only partially noticed

Usage:
  python3 qc_checks.py IMG [IMG ...] [--studies]
"""
from __future__ import annotations

import base64
import io
import json
import os
import sys
import urllib.request
from pathlib import Path

from PIL import Image

BASE_URL = os.environ.get("IBF_EVAL_BASE_URL", "http://192.168.3.96:8080/v1")
CHAT_MODEL = os.environ.get("IBF_EVAL_CHAT_MODEL", "Qwen3.8")
TOKEN = os.environ.get("IBF_EVAL_TOKEN", "sk-noop")


def border_ink(path, dark: int = 170, gap: int = 4, jump: int = 8,
               frac_limit: float = 0.02, deficit_limit: float = 8.0,
               edge_limit: float = 0.10, gate: bool = True) -> dict:
    """Three complementary border metrics.

    dark_frac    fraction of the outer 3-px ring below `dark` luminance
                 (heavy frames, edge leaks, vignetted t12-class rings)
    ring_deficit how much darker the outer 2-px mean is than the inner
                 4-8 px mean (broad dark rims; flat paper ~0, paper-vignette
                 heroes ~1-5, framed studies tens)
    edge_frac    fraction of perimeter positions with a luminance JUMP
                 >= `jump` between the outermost row and the row `gap` px
                 in (edge discontinuities on heavy marks)

    `gate=False` reports metrics only (heroes). Limit rationale: see the
    calibration record in the module docstring.
    """
    g = Image.open(str(path)).convert("L")
    w, h = g.size
    px = g.load()
    ring = []
    for x in range(w):
        ring += [px[x, y] for y in (0, 1, 2, h - 3, h - 2, h - 1)]
    for y in range(3, h - 3):
        ring += [px[x, y] for x in (0, 1, 2, w - 3, w - 2, w - 1)]
    dark_frac = sum(1 for v in ring if v < dark) / len(ring)

    perim = []
    for x in range(w):
        perim.append((px[x, 0], px[x, gap]))
        perim.append((px[x, h - 1], px[x, h - 1 - gap]))
    for y in range(gap, h - gap):
        perim.append((px[0, y], px[gap, y]))
        perim.append((px[w - 1, y], px[w - 1 - gap, y]))
    edge_frac = sum(1 for a, b in perim if abs(a - b) >= jump) / len(perim)

    def rect_mean(y0, y1, x0, x1):
        s = n = 0
        for y in range(y0, y1):
            for x in range(x0, x1):
                s += px[x, y]
                n += 1
        return s / n

    om = (rect_mean(0, 2, 0, w) + rect_mean(h - 2, h, 0, w)
          + rect_mean(2, h - 2, 0, 2) + rect_mean(2, h - 2, w - 2, w)) / 4
    im_ = (rect_mean(4, 8, 0, w) + rect_mean(h - 8, h - 4, 0, w)
           + rect_mean(8, h - 8, 0, 4) + rect_mean(8, h - 8, w - 4, w)) / 4
    deficit = im_ - om
    ok = (dark_frac <= frac_limit and deficit <= deficit_limit
          and edge_frac <= edge_limit)
    return {"file": str(path), "metric": "border_ink",
            "dark_frac": round(dark_frac, 4),
            "ring_deficit": round(deficit, 1),
            "edge_frac": round(edge_frac, 4),
            "limits": {"dark_frac": frac_limit, "deficit": deficit_limit,
                       "edge": edge_limit},
            "passed": ok if gate else None}


SYSTEM = ("You are a meticulous inspector of AI-generated illustration "
          "assets. Examine the ENTIRE image, including all edges and "
          "corners. Flag ONLY marks that do not belong to a hand-drawn "
          "field-guide illustration, in two classes:\n"
          "TEXT: any written letters, words, digits, labels, captions, "
          "handwritten or printed notes, or annotation glyphs (arrows, "
          "leader lines, underlines), legible or garbled.\n"
          "STRUCTURAL ARTIFACTS: geometrically RULE-STRAIGHT marks — "
          "rectangular frame outlines of any thickness (including 1-pixel "
          "hairlines and frames inset a few pixels from the canvas edge), "
          "registration or crop marks, repeated watermark-like elements, "
          "perfect double contours hugging the subject. Rule-straight is "
          "the discriminator: real pen/brush work is irregular.\n"
          "IGNORE legitimate content: birds, feathers, branches, ink wash, "
          "color patches, splatter, paper grain, shadows, vignetting, "
          "soft edges.\n"
          "Respond with ONLY a JSON object:\n"
          '{"text": {"present": true|false, "confidence": 0.0-1.0, '
          '"samples": ["up to 5 short strings of any text you read, '
          'possibly garbled"]}, '
          '"artifacts": [{"kind": "frame|registration_mark|halo|'
          'watermark|other", "location": "short description", '
          '"confidence": 0.0-1.0}], '
          '"verdict": "clean"|"flag"}')

# Textured-plate variant (wave-6.2): the probe is pointed at the FINAL
# composite - AI-generated figures PLUS our own deterministic typography
# and chrome. The raw-asset contract above would flag our scale (perfectly
# straight rules) and our text, both of which are INTENDED here; the
# whitelist makes provenance the discriminator instead.
SYSTEM_TEXTURED = (
    "You are a meticulous inspector of a FINISHED composite bird-species "
    "plate. It combines AI-GENERATED illustration figures (a hero bird on "
    "a slanted branch, a fanned wing study, a head study) with "
    "DETERMINISTIC typography and chrome drawn by SOFTWARE. Flag ONLY "
    "marks that do not belong to these intended classes:\n"
    "ILLUSTRATION: hand-drawn birds, wings, heads, branches, ink wash.\n"
    "TYPOGRAPHY: casual HANDWRITTEN SCRIPT lettering in every role - a "
    "large centered common-name title, an italic scientific name, a "
    "family name, a left column of measurements and bulleted Habitat / "
    "Field-marks sections, a Behaviour paragraph top-right, small axis "
    "digits and a 'BODY LENGTH' caption. Script may sit on FAINT lighter "
    "paper-coloured patches: these backings are intended; do not flag "
    "their edges.\n"
    "CHROME: a geometrically PERFECT dual rule scale at the right "
    "(straight vertical inch and centimetre rules, horizontal ticks, "
    "digit labels, zero-based) - perfect straightness here is the "
    "software telling, not an artifact; plus a few small coloured stamp "
    "dots low on the plate; plus paper mottling throughout.\n"
    "Flag ONLY: frame outlines or hairline rectangles that are not part "
    "of the scale; registration or crop marks; watermarks; halos or "
    "double contours tracing a figure; residual dashed/grid pattern "
    "anywhere INSIDE a figure; duplicated, smeared, or NON-SCRIPT "
    "(printed, typewriter or sans-serif) lettering; stray ink fitting "
    "no class above.\n"
    "Respond with ONLY a JSON object:\n"
    '{"text": {"present": true|false, "confidence": 0.0-1.0, '
    '"samples": ["up to 5 short strings of any text you read, '
    'possibly garbled"]}, '
    '"artifacts": [{"kind": "frame|registration_mark|halo|'
    'watermark|other", "location": "short description", '
    '"confidence": 0.0-1.0}], '
    '"verdict": "clean"|"flag"}')


def _post_json(payload: dict, timeout: int = 300) -> str:
    req = urllib.request.Request(
        BASE_URL + "/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {TOKEN}"})
    resp = json.load(urllib.request.urlopen(req, timeout=timeout))
    return resp["choices"][0]["message"]["content"]


def _parse_model_json(raw: str) -> dict:
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.lower().startswith("json"):
            raw = raw[4:]
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {"parse_error": raw[:300]}


def artifact_probe(path, max_side: int = 1024,
                   expect_text: bool = False) -> dict:
    """One autonomous vision call: spurious text + structural artifacts.
    Raw generated assets only (see module docstring for scope).
    `expect_text=True` for FULLY-TEXTURED plates: the deterministic
    typography (title, columns, behavior, scale) is then OUR OWN work and
    legitimate; only structural artifacts can still flag."""
    im = Image.open(str(path)).convert("RGB")
    im.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    raw = _post_json({
        "model": CHAT_MODEL, "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system",
             "content": SYSTEM_TEXTURED if expect_text else SYSTEM},
            {"role": "user", "content": [
                {"type": "image_url",
                 "image_url": {"url":
                               "data:image/png;base64," + b64}},
                {"type": "text",
                 "text": "Inspect this asset. Answer with the JSON object "
                         "only."}]},
        ]})
    d = _parse_model_json(raw)
    text = d.get("text") or {}
    arts = d.get("artifacts") or []
    verdict = d.get("verdict")
    if isinstance(d, dict) and d.get("parse_error"):
        return {"file": str(path), "metric": "artifact_probe",
                "model": CHAT_MODEL, "error": d["parse_error"]}
    clean = ((not text.get("present")) or expect_text) and not arts
    return {"file": str(path), "metric": "artifact_probe",
            "model": CHAT_MODEL,
            "expect_text": bool(expect_text),
            "text": {"present": bool(text.get("present")),
                     "confidence": text.get("confidence"),
                     "samples": text.get("samples") or []},
            "artifacts": arts,
            "verdict": verdict if verdict in ("clean", "flag")
            else ("clean" if clean else "flag"),
            "passed": bool(clean)}


def spurious_text(path, max_side: int = 1024) -> dict:
    """Backward-compatible one-bit text probe (artifact_probe projection)."""
    p = artifact_probe(path, max_side=max_side)
    t = p.get("text", {})
    return {"file": str(p.get("file", str(path))),
            "metric": "spurious_text", "model": CHAT_MODEL,
            "present": t.get("present"), "confidence": t.get("confidence"),
            "samples": t.get("samples")}


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    studies = "--studies" in sys.argv
    for arg in args:
        print(json.dumps(border_ink(Path(arg), gate=studies),
                         ensure_ascii=False))
        try:
            print(json.dumps(artifact_probe(Path(arg)), ensure_ascii=False))
        except Exception as e:  # noqa: BLE001
            print(json.dumps({"file": str(arg), "metric": "artifact_probe",
                              "error": repr(e)[:200]}, ensure_ascii=False))
