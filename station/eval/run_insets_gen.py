#!/usr/bin/env python3
"""Wave 4.3 — dedicated generation of the two study insets (wing, head).

Focused prompts: each element is generated ALONE (no hero layout to
contaminate it) so anatomy errors stay localised and per-element editable
through the verified /images/edits channel. Artifacts land as
t12-wing-study.png / t12-head-study.png for the assembler.
"""
from __future__ import annotations

import base64
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ART = HERE / "artifacts"
BASE_URL = "http://192.168.3.96:8080/v1"

JOBS = [
    ("t12-wing-study.png", "1200x900",
     "A detailed field-guide plate INSET: the folded WING of a Downy "
     "Woodpecker (Dryobates pubescens), full coverts through the "
     "secondaries, slightly fanned, lying flat and complete. Jet-black "
     "feathers densely CHECKERED with neat rounded white and pale-gold "
     "spots, a bold solid BLACK upper-wing region, fine pale edging on the "
     "greater coverts, and a broad pale grey-white panel of the lesser "
     "coverts and scapulars. Painterly ornithological study with crisp "
     "delicate linework on warm aged-cream parchment. SHOW ONLY THE WING: "
     "no bird body, no head, no bill, no perch. ABSOLUTELY NO text, letters, "
     "digits, labels, arrows, captions, borders or frames — a pure wing "
     "study filling the frame with a thin margin of plain parchment."),
    ("t12-head-study.png", "1200x1200",
     "A detailed field-guide plate INSET: CLOSE-UP PROFILE STUDY of an "
     "adult male Downy Woodpecker (Dryobates pubescens) HEAD in side "
     "profile facing LEFT: jet-black cap, clean white face and throat, a "
     "thin black moustachial (malar) stripe through the eye, a small "
     "CRIMSON-RED PATCH ON THE NAPE only (rear of the crown, no red "
     "elsewhere), a short STUBBY straight black bill clearly shorter than "
     "the head, slate-grey feet skin not shown. Delicate painterly "
     "ornithological study with crisp fine linework on warm aged-cream "
     "parchment. Show ONE head only with exactly ONE bill (a mirrored or "
     "double bill is forbidden); no body, no wing, no perch, no branch. "
     "ABSOLUTELY NO text, letters, digits, labels, captions, borders or "
     "frames — a pure head study filling the frame with a thin margin of "
     "plain parchment."),
]


def main() -> None:
    for name, size, prompt in JOBS:
        payload = {"model": "sensenova-u1", "prompt": prompt, "n": 1,
                   "size": size, "steps": 8, "enhance": False}
        (ART / f"prompt-{name[:-4]-''.join(['-'])}.txt".replace(
            "-study-", "-study-")).write_text(prompt + "\n") if False else None
        out = ART / name
        img = None
        for attempt in range(4):
            t0 = time.time()
            try:
                req = urllib.request.Request(
                    BASE_URL + "/images/generations",
                    data=json.dumps(payload).encode(),
                    headers={"Content-Type": "application/json",
                             "Authorization": "Bearer sk-noop"})
                resp = urllib.request.urlopen(req, timeout=1800)
                img = base64.b64decode(json.load(resp)["data"][0]["b64_json"])
                break
            except urllib.error.HTTPError as e:
                print(f"{name} attempt {attempt+1}: HTTP {e.code} "
                      f"{e.read().decode(errors='replace')[:200]!r} "
                      f"({time.time()-t0:.0f}s) — retrying in 60s", flush=True)
                time.sleep(60)
        if img is None:
            print(f"{name} FAILED after retries", flush=True)
            continue
        out.write_bytes(img)
        print(f"{name}: OK in {time.time()-t0:.0f}s, {len(img):,} bytes",
              flush=True)


if __name__ == "__main__":
    main()
