#!/usr/bin/env python3
"""Phase 2 — fix wave (queued behind the hero paper re-run; one image
slot, run when it is free).

Jobs:
  t13-head-b2.png   CONDITIONED REGEN: burtonsville (clean closed short
                    bill) as primary ref, downey-male-a sharpness backup;
                    HEAD_BODY v2 (clean closed bill-tip + absolutely-no-text
                    clauses). The pd-male-front ref's soft, ambiguous tip
                    is what the edit channel copied as the blunted tip on
                    t13-head-b (owner-reported 2026-10-06).
  t13-wing-a2.png   SURGICAL CORRECTION of t13-wing-a: erase the
                    hallucinated 'INSET:' label (prompt-word bleed), the
                    hairline frame line, and the white shred at the left
                    edge — feathers untouched. First exercise of the
                    production correction path (edit channel, 50 steps).

Same journaling/logging conventions as the main grid (gen-t13.log,
contract-tagged prompt files, ground metrics; flat policy with one
strengthened retry).
"""
from __future__ import annotations

import base64
import io
import json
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
from run_phase2_gen import (CONTRACTS, COND_FOCUS, HEAD_BODY,  # noqa: E402
                            _ref_b64)

CORR_WING = (
    "Surgically clean the surroundings of this painted wing study while "
    "keeping the wing drawing itself EXACTLY unchanged (same feathers, same "
    "spot pattern, same ink-and-wash style, same position and angle): "
    "(1) remove the 'INSET:' label text at the top entirely; (2) remove the "
    "thin rectangular border frame line around the image; (3) remove the "
    "small torn white paper fleck at the far left edge. Leave the flat cream "
    "paper background uniform and empty everywhere. "
) + CONTRACTS["flat"][0]


def b64_file(p: Path, max_side: int = 1280) -> str:
    im = Image.open(p)
    im.draft(None, (max_side, max_side))
    if max(im.size) > max_side:
        im.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    im.convert("RGB").save(buf, "JPEG", quality=92)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def run(name: str, size: str, prompt: str, images_b64: list[str],
        refs_log: list[str]) -> None:
    print(f"== {name} [fix-wave]", flush=True)
    out = ART / name
    verdict = "NO_IMAGE"
    for attempt in (1, 2):
        text = prompt + (CONTRACTS["flat"][1] if attempt == 2 else "")
        (ART / f"prompt-{name[:-4]}-fix-attempt{attempt}.txt").write_text(
            text + "\n")
        t0 = time.time()
        # The correction job takes an arbitrary target file (not a REFS
        # entry), so the transport is called directly here.
        img = None
        payload = {"model": MODEL, "images": images_b64, "prompt": text,
                   "n": 1, "size": size, "steps": 50}
        for ta in range(3):
            req = urllib.request.Request(
                BASE_URL + "/images/edits",
                data=json.dumps(payload).encode(),
                headers={"Content-Type": "application/json",
                         "Authorization": "Bearer sk-noop"})
            try:
                resp = urllib.request.urlopen(req, timeout=2400)
                img = base64.b64decode(
                    json.load(resp)["data"][0]["b64_json"])
                break
            except Exception as e:  # noqa: BLE001
                print(f"  transport {ta + 1}/3: {type(e).__name__} "
                      f"({time.time() - t0:.0f}s)", flush=True)
                time.sleep(30)
        dur = time.time() - t0
        if img is None:
            continue
        out.write_bytes(img)
        gf = ground_flat(out)
        verdict = "PASS" if gf["passed"] else "DEGRADED"
        rec = {"job": name, "kind": "fix-wave", "attempt": attempt,
               "refs": refs_log, "elapsed_s": round(dur, 1),
               "bytes": len(img), "contract": "flat", "verdict": verdict,
               **gf}
        (ART / "gen-t13.log").open("a").write(json.dumps(rec) + "\n")
        print(f"  attempt {attempt}: {verdict} {dur:.0f}s "
              f"(sigma={gf['sigma']} dC={gf['corner_delta']} "
              f"f={gf['outlier_frac']})", flush=True)
        if gf["passed"]:
            break
    print(f"== {name} final: {verdict}", flush=True)


if __name__ == "__main__":
    t_all = time.time()
    head_cond = ("The attached reference photographs show the REAL Downy "
                 "Woodpecker. Match its ANATOMY faithfully - especially "
                 f"{COND_FOCUS['head']}; the PRIMARY reference shows the "
                 "correct SHORT CLOSED bill shape and a clean pointed tip. "
                 "Produce a NEW painted study in the style and background "
                 "specified below; do not copy the photograph's background, "
                 "lighting or viewpoint. ")
    run("t13-head-b2.png", "1200x1200",
        head_cond + HEAD_BODY,
        [_ref_b64("wiki-burtonsville-head.jpg"),
         _ref_b64("wiki-downey-male-a.jpg")],
        ["wiki-burtonsville-head.jpg", "wiki-downey-male-a.jpg"])
    run("t13-wing-a2.png", "1200x900", CORR_WING,
        [b64_file(ART / "t13-wing-a.png")], ["t13-wing-a.png (target)"])
    print(f"fix wave done in {(time.time() - t_all) / 60:.1f} min", flush=True)
