#!/usr/bin/env python3
"""Phase 2 — conditioning A/B grid under the D-028 flat-ground contract.

Three subjects, two variants each (sequential — one image VRAM slot on
monster):
  hero  t13-hero-{a,b}.png   A: prompt-only            B: field references
  wing  t13-wing-{a,b}.png   A: prompt-only            B: aab-flight + mbo
  head  t13-head-{a,b}.png   A: prompt-only            B: bill-length refs

Contracts (D-028, rider 3 2026-10-06): STUDIES generate on the flat
solid #FAF7F0 ground (gate-policed via ground_check). The HERO is
exempt — it generates on the watercolor-PAPER ground (soft warm cream
fiber mottle + subtle edge vignette): the hero's ground IS the plate's
page substrate (the compositor derives the page tone from it), so its
texture is the handmade page; studies must stay flat to cut seamlessly
into it. Hero ground metrics are logged descriptively, ungated.

Channel discipline (wave-4 lesson): A variants go through /images/
generations (8-step fast path); B variants go through /images/edits with
the reference photographs as `images` (50-step edit recipe) — the
verified reference-conditioning route.

Every attempt is journaled (D-022): prompt files (contract-tagged) + a
JSONL log carrying the ground metrics and contract tag. Policy: fail ->
ONE retry with the strengthened reminder -> still fail = DEGRADED
(asset kept, flagged).

Usage: python3 run_phase2_gen.py [hero|wing|head ...]  (default: all)
"""
from __future__ import annotations

import base64
import io
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
ART = HERE / "artifacts"
REFS = HERE / "references" / "full"
BASE_URL = "http://192.168.3.96:8080/v1"
MODEL = "sensenova-u1"

from ground_check import ground_flat  # noqa: E402

CONTRACT = (
    "BACKGROUND CONTRACT: the background is a perfectly flat, matte, uniform "
    "SOLID COLOUR - warm paper cream, the single tone #FAF7F0 - covering the "
    "ENTIRE canvas identically to the outermost pixels. NO paper grain, NO "
    "texture, NO mottle, NO vignette, NO shadows, NO edge darkening, NO "
    "gradient of any kind. The drawing does not touch the canvas edges. "
)
STRENGTH = (
    "STRICT REQUIREMENT: the previous attempt came back with a textured or "
    "vignetted background. Redraw with a PERFECTLY FLAT solid cream "
    "background - zero texture, zero vignette, zero edge effects, uniform "
    "right to the border. "
)
HERO_PAPER_CONTRACT = (
    "BACKGROUND CONTRACT (hero): the background is a softly textured "
    "WATERCOLOR PAPER ground - warm cream with gentle fibre mottling and a "
    "SUBTLE darkening vignette toward the outer edges, like an aged "
    "field-notebook page. The texture must be quiet and tonal: no stains, "
    "no dirt, no spots, no borders or frames, no harsh gradient steps. The "
    "drawing does not touch the canvas edges. "
)
HERO_PAPER_STRENGTH = (
    "STRICT REQUIREMENT: the previous attempt missed the soft watercolor-"
    "paper ground. Redraw on subtly textured warm cream watercolor paper "
    "with a gentle vignette toward the edges - quiet fibre mottle, no "
    "stains, no frames, and no flat sterile field either. "
)
CONTRACTS = {"flat": (CONTRACT, STRENGTH),
             "paper": (HERO_PAPER_CONTRACT, HERO_PAPER_STRENGTH)}

HERO_BODY = (
    "Detailed field-guide specimen illustration of a Downy Woodpecker "
    "(Dryobates pubescens), adult MALE, perched on a short weathered dead "
    "stump, three-quarter FRONT pose facing slightly left, upright posture, "
    "feet gripping the top of the stump. Anatomy: SMALL compact body; jet-"
    "black crown and nape with a small CRIMSON-RED nape patch; clean WHITE "
    "face with a thin black malar stripe through the eye; a very short "
    "STUBBY black bill (noticeably shorter than the head - the key mark "
    "against the Hairy Woodpecker); boldly SCALLOPED black-and-white barred "
    "back and wings with neat ROUNDED white spots (no elongated streaks); "
    "pure white unstreaked underparts; black belly band; long black tail "
    "braced against the rear of the stump. A slim bare branch rises "
    "vertically just beside the bird's RIGHT flank from top to bottom of "
    "the frame; the tail tip crosses naturally toward the LOWER-RIGHT "
    "CORNER (a deliberate relaxed overlap - do not avoid the corner). "
    "Delicate pencil-and-watercolor field-notebook register: fine confident "
    "linework, restrained washes, quiet palette (jet black, warm cream, "
    "muted brown, one small crimson accent). No text, no letters, no "
    "digits, no labels, no rulers, no borders, no frames, no captions. "
)
WING_BODY = (
    "Detailed field-guide study of the WING of a Downy Woodpecker "
    "(Dryobates pubescens) spread and viewed from below (ventral), slightly "
    "fanned, complete from carpal joint to the longest secondary, lying "
    "flat. Jet-black feathers densely CHECKERED with neat, ROUNDED, "
    "SCALLOPED white and pale-gold spots - the white marks are short "
    "ROUNDED bars, never elongated, never streaked or tear-shaped; a bold "
    "solid black panel over the inner wing; fine pale edging on the greater "
    "coverts; a broad pale grey-white panel of lesser coverts and "
    "scapulars at the leading edge. Painterly ornithological study with "
    "crisp delicate linework, restrained palette (jet black, cream, muted "
    "brown, pale gold). Show ONLY the wing: no bird body, no head, no "
    "bill, no perch, a thin plain margin around it. ABSOLUTELY NO text, "
    "no letters, no words, no digits, no labels, no annotations, no "
    "arrows, no borders or frames. "
)
HEAD_BODY = (
    "Detailed field-guide plate INSET: CLOSE-UP NEAR-PROFILE STUDY of an "
    "adult male Downy Woodpecker (Dryobates pubescens) HEAD facing left: "
    "jet-black crown, clean WHITE face and throat, a thin black malar "
    "stripe through the eye, a small CRIMSON-RED nape patch at the rear of "
    "the crown (no red elsewhere), a large dark rounded eye. BILL: very "
    "SHORT, STUBBY, dagger-like, straight, black - about the LENGTH OF THE "
    "EYE'S DIAMETER, clearly shorter than half the head (a long or pointed "
    "bill is WRONG); the bill comes to a CLEAN CLOSED POINT at the tip - "
    "no blunting, no notch, no flare, no smudge. A suggestion of white "
    "underparts below the jaw with a few fine throat strokes. Delicate "
    "pencil-and-watercolor field-notebook study, crisp fine linework, "
    "restrained palette (jet black, clean white, muted grey, one small "
    "crimson). Show ONE head with exactly ONE bill (a mirrored or double "
    "bill is forbidden); no body, no wing, no perch, no branch. "
    "ABSOLUTELY NO text, no letters, no words, no digits, no labels, no "
    "annotations, no arrows, no borders or frames. "
)
COND_FOCUS = {
    "hero": "the compact body proportions, the very short stubby bill and "
            "the round scalloped barring",
    "wing": "the spread-wing shape and the ROUNDED, SCALLOPED white spot "
            "pattern - never streaked or tear-shaped",
    "head": "the VERY SHORT, STUBBY bill proportions and the clean white "
            "face",
}

JOBS = [
    # (out, size, kind, prompt_body, refs, cond_focus_key, contract)
    ("t13-hero-a.png", "1760x2368", "gen", HERO_BODY, [], "hero", "paper"),
    ("t13-hero-b.png", "1760x2368", "edit", HERO_BODY,
     ["wiki-downey-male-a.jpg", "aab-hero-stump.jpg"], "hero", "paper"),
    ("t13-wing-a.png", "1200x900", "gen", WING_BODY, [], "wing", "flat"),
    ("t13-wing-b.png", "1200x900", "edit", WING_BODY,
     ["aab-flight.jpg", "mbo-atym-wing.jpg"], "wing", "flat"),
    ("t13-head-a.png", "1200x1200", "gen", HEAD_BODY, [], "head", "flat"),
    ("t13-head-b.png", "1200x1200", "edit", HEAD_BODY,
     ["wiki-pd-male-front.jpg", "wiki-burtonsville-head.jpg"], "head",
     "flat"),
]


def _ref_b64(name: str, max_side: int = 1280) -> str:
    im = Image.open(REFS / name)
    im.draft(None, (max_side, max_side))
    if max(im.size) > max_side:
        im.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    im.convert("RGB").save(buf, "JPEG", quality=90)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _call(kind: str, prompt: str, size: str, refs: list[str],
          timeout: int) -> bytes | None:
    if kind == "gen":
        url, payload = BASE_URL + "/images/generations", {
            "model": MODEL, "prompt": prompt, "n": 1, "size": size,
            "steps": 8, "enhance": False}
    else:
        url, payload = BASE_URL + "/images/edits", {
            "model": MODEL, "images": [_ref_b64(r) for r in refs],
            "prompt": prompt, "n": 1, "size": size, "steps": 50}
    for attempt in range(3):
        t0 = time.time()
        try:
            req = urllib.request.Request(
                url, data=json.dumps(payload).encode(),
                headers={"Content-Type": "application/json",
                         "Authorization": "Bearer sk-noop"})
            resp = urllib.request.urlopen(req, timeout=timeout)
            return base64.b64decode(json.load(resp)["data"][0]["b64_json"])
        except (urllib.error.HTTPError, Exception) as e:  # noqa: BLE001
            msg = getattr(e, "read", lambda: b"")()
            msg = msg.decode(errors="replace")[:200] if isinstance(msg, bytes) else ""
            print(f"  transport {attempt + 1}/3: {type(e).__name__} {msg} "
                  f"({time.time() - t0:.0f}s)", flush=True)
            time.sleep(30)
    return None


def run_job(out_name: str, size: str, kind: str, body: str,
            refs: list[str], focus: str, contract: str) -> None:
    stem = out_name[:-4]
    contract_text, strength = CONTRACTS[contract]
    print(f"== {out_name} [{kind}/{contract}] {size}", flush=True)
    out = ART / out_name
    verdict = "NO_IMAGE"
    for attempt in (1, 2):
        cond = ""
        if kind == "edit":
            cond = ("The attached reference photographs show the REAL Downy "
                    "Woodpecker. Match its ANATOMY faithfully - especially "
                    f"{COND_FOCUS[focus]}. Produce a NEW painted study in "
                    "the style and background specified below; do not copy "
                    "the photograph's background, lighting or viewpoint. ")
        prompt = (cond + body
                  + (strength if attempt == 2 else "") + contract_text)
        (ART / f"prompt-{stem}-{contract}-attempt{attempt}.txt").write_text(
            prompt + "\n")
        t0 = time.time()
        img = _call(kind, prompt, size, refs,
                    timeout=2400 if kind == "edit" else 1800)
        dur = time.time() - t0
        if img is None:
            continue
        out.write_bytes(img)
        gf = ground_flat(out)
        if contract == "paper":
            # D-028 rider 3: the hero's paper ground is the page substrate
            # itself — metrics are descriptive, ungated, no retry policy.
            verdict = "INFO"
            rec = {"job": out_name, "kind": kind, "attempt": attempt,
                   "refs": refs, "elapsed_s": round(dur, 1),
                   "bytes": len(img), "contract": "paper",
                   "verdict": "INFO (ungated — hero paper contract)", **gf}
            (ART / "gen-t13.log").open("a").write(json.dumps(rec) + "\n")
            print(f"  attempt {attempt}: {verdict} {dur:.0f}s "
                  f"(sigma={gf['sigma']} dC={gf['corner_delta']} "
                  f"out={gf['outlier_frac']})", flush=True)
            break
        verdict = "PASS" if gf["passed"] else "DEGRADED"
        rec = {"job": out_name, "kind": kind, "attempt": attempt,
               "refs": refs, "elapsed_s": round(dur, 1),
               "bytes": len(img), "contract": "flat", "verdict": verdict,
               **gf}
        (ART / "gen-t13.log").open("a").write(json.dumps(rec) + "\n")
        print(f"  attempt {attempt}: {verdict} {dur:.0f}s "
              f"(sigma={gf['sigma']} dC={gf['corner_delta']} "
              f"out={gf['outlier_frac']})", flush=True)
        if gf["passed"]:
            break
    print(f"== {out_name} final: {verdict}", flush=True)


if __name__ == "__main__":
    subjects = [a.lower() for a in sys.argv[1:]] or None
    t_all = time.time()
    for spec in JOBS:
        stem = spec[0]
        if subjects and not any(s in stem for s in subjects):
            continue
        run_job(*spec)
    print(f"grid done in {(time.time() - t_all) / 60:.1f} min", flush=True)
