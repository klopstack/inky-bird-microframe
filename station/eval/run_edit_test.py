#!/usr/bin/env python3
"""Wave 2d: live image-EDIT test — the IBF correction path on the local stack.

Takes the t4 U1 plate, sends it to sensenova-u1's /v1/images/edits THROUGH
llama-swap (so the probe settles whether the route is proxied — decides
[local_stack].edit_capable), with a hand-written correction instruction that
targets the t4 defects (garbled habitat/field-mark text, incoherent ruler,
face wash). Saves t7 + timing.
"""
from __future__ import annotations

import base64
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE = "http://192.168.3.96:8080/v1"
HERE = Path(__file__).resolve().parent
ART = HERE / "artifacts"
SOURCE = ART / "t4-u1-plate-fast8.png"

INSTRUCTION = """Correct the following defects in the attached field-journal plate of the
Downy Woodpecker (Dryobates pubescens) while preserving its overall layout, the
large centered specimen, typography, and the four palette swatches at the bottom:

1. The "Habitat" paragraph is garbled. Replace it with clean, fully legible text:
"Forested areas (hardwood, mixed, and coniferous) throughout most of eastern
North America. Nesting species; nests in self-excavated cavities in dead or
living trees."
2. Several field-mark bullet lines contain garbled fragments. Replace the FIELD
MARKS list with exactly these six legible bullets:
- Smallest North American woodpecker; overall compact build
- Short, stubby black bill noticeably shorter than the head
- Boldly scalloped black-and-white barred back and wings
- Clean pure-white underparts with no streaking
- Male bears a small crimson-red patch on the nape
- White outer rectrices conspicuous in flight
3. The BODY LENGTH ruler is mislabeled with incoherent tick values. Redraw it as a
clean vertical ruler labeled "BODY LENGTH: 14-18 cm (5.5-7 in)".
4. Remove the pale yellow wash on the face; the downy woodpecker's face is clean
white. Keep the small red nape patch on the male.

Keep the title "Downy Woodpecker / Dryobates pubescens" and the caption
"SCHEMATIC - NOT TO SCALE"."""


def main() -> None:
    b64 = base64.b64encode(SOURCE.read_bytes()).decode("ascii")
    payload = {
        "model": "sensenova-u1",
        "images": [b64],
        "prompt": INSTRUCTION,
        "n": 1,
        # 50 steps: the adapter's edit recipe (the 8-step LoRA fast path is
        # tuned for fresh generations; edits warrant the fuller pass).
        "steps": 50,
        "size": "1200x1600",
        # Leave enhance at the adapter default (edit PE is on by env default).
    }
    req = urllib.request.Request(
        BASE + "/images/edits",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer sk-noop"})
    t0 = time.time()
    try:
        resp = urllib.request.urlopen(req, timeout=2400)
        body = json.load(resp)
    except urllib.error.HTTPError as e:
        print(f"EDIT ROUTE FAILURE after {time.time()-t0:.1f}s: HTTP {e.code}")
        print(e.read().decode(errors="replace")[:800])
        (ART / "t7-edit-error.json").write_text(e.read().decode(errors="replace"))
        return
    dur = time.time() - t0
    b64out = body["data"][0]["b64_json"]
    img = base64.b64decode(b64out)
    out = ART / "t7-u1-plate-corrected.png"
    out.write_bytes(img)
    print(f"t7 edit: OK in {dur:.1f}s | {len(img):,} bytes | {out.name}")
    print("NOTE: first edit job also pays any u1/infographic swap-in cost.")


if __name__ == "__main__":
    main()
