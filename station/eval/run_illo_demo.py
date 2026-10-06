#!/usr/bin/env python3
"""Wave 4 — production-flow demo: illustration-only generation + the
deterministic compositor + the real review gate.

The prompt (the one transport adaptation that matters for this design)
confines the model to the SPECIMEN ZONE of the fixed plate partition: no
lettering, no insets, no rulers anywhere, left third and right edge kept
blank paper. Everything textual is then set by composite_prototype from the
VALIDATED profile; the result goes through the untouched _parse_review gate
the same way a production plate would.

Prompt adaptation is deliberately spelled out in full here and stored to
artifacts/prompt-plate-illo-attempt1.txt so the experiment is reproducible
standalone.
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
sys.path.insert(0, str(HERE.parent / "controller" / "src"))
sys.path.insert(0, str(HERE))
import inky_bird_frame  # noqa: E402  (bind to vendored tree)
assert "controller/src" in str(inky_bird_frame.__path__[0])

from fixtures import ALLOWED_DOMAINS, profile, references, species  # noqa: E402
from inky_bird_frame.backends import LocalStackBackend  # noqa: E402
from inky_bird_frame.codex_runner import _parse_review  # noqa: E402
from composite_prototype import compose  # noqa: E402

BASE_URL = "http://192.168.3.96:8080/v1"
ART = HERE / "artifacts"

ILLO_PROMPT = (
    "A single classic field-guide plate ILLUSTRATION of an adult MALE Downy "
    "Woodpecker (Dryobates pubescens), the smallest North American "
    "woodpecker: jet-black cap and back boldly scalloped with neat rounded "
    "white spots, clean PURE WHITE underparts (breast, belly and flanks must "
    "be white, no tan or buff wash), clean white face with black loral "
    "stripe, a SMALL CRIMSON-RED PATCH ON THE NAPE only (rear of the crown, "
    "no other red anywhere, no red on the back, rump or tail), short stubby "
    "black bill, slate-grey feet gripping a short weathered bare tree snag. "
    "Pose: three-quarter VIEW FACING THE VIEWER (head turned toward the "
    "front, both eye and full bill clearly visible). A full side profile "
    "facing left or right is FORBIDDEN. Painterly ornithological style with "
    "crisp linework, entire body and tail fully visible.\n\n"
    "COMPOSITION CONSTRAINTS (critical): the bird and its small perch occupy "
    "only the CENTRE-RIGHT of the canvas, fully contained inside the right "
    "two thirds, with generous empty-margin clearance on every side. "
    "ABSOLUTELY NOTHING of the bird — not even the bill tip — may enter the "
    "LEFT THIRD of the canvas: the bill tip and the leftmost feather must "
    "both lie right of the 45-percent width line. The extreme RIGHT EDGE "
    "(past the 95-percent width line) must stay empty paper. The ENTIRE "
    "left third and the right edge are empty, flat, untouched aged-paper "
    "background. Nothing may descend into the bottom fifth of the canvas. "
    "ABSOLUTELY NO text, letters, digits, labels, captions, rulers, scales, "
    "diagrams, inset images, borders or frames anywhere on the image — it "
    "is a pure illustration on warm aged-cream parchment with subtle paper "
    "grain and gentle, even lighting."
)


def main() -> None:
    tag = sys.argv[1] if len(sys.argv) > 1 else "t11"
    (ART / f"prompt-plate-illo-{tag.replace('t', 'attempt')}.txt").write_text(
        ILLO_PROMPT + "\n")
    prof = profile()
    sp = species()

    # 1) Illustration-only generation (u1 fast-8 recipe, measured stable).
    #    Bounded retry: llama-swap redeploy windows 404 and model swaps 500
    #    ('group: model unloaded') — the same transients the production
    #    backend needs to absorb (OF-L3).
    payload = {"model": "sensenova-u1", "prompt": ILLO_PROMPT, "n": 1,
               "size": "1200x1600", "steps": 8, "enhance": False}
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
            body = json.load(resp)
            img = base64.b64decode(body["data"][0]["b64_json"])
            break
        except urllib.error.HTTPError as e:
            print(f"{tag} attempt {attempt+1}: HTTP {e.code} "
                  f"{e.read().decode(errors='replace')[:200]!r} "
                  f"({time.time()-t0:.0f}s) — retrying in 60s", flush=True)
            time.sleep(60)
    assert img is not None, f"{tag} generation failed after 4 attempts"
    illo = ART / f"{tag}-u1-illustration.png"
    illo.write_bytes(img)
    print(f"{tag} generation: OK in {time.time()-t0:.0f}s, {len(img):,} bytes",
          flush=True)

    # 2) Deterministic text composite (Caveat hand-lettering).
    composed = ART / f"{tag}-composited-caveat.png"
    compose(illo, prof, sp, composed, "caveat")

    # 3) The real review gate on the COMPOSITED plate.
    backend = LocalStackBackend(BASE_URL, "sk-noop", "Qwen3.8", "sensenova-u1",
                                effort="low")
    t0 = time.time()
    backend.review_plate(
        sp, prof, references(), composed,
        [HERE / r.filename for r in references()],
        ART / f"review-{tag}-raw.json", ART / f"review-{tag}.log",
        allowed_domains=ALLOWED_DOMAINS,
    )
    rv = _parse_review(json.loads((ART / f"review-{tag}-raw.json").read_text()),
                       prof, ALLOWED_DOMAINS)
    out = {"passed": rv.passed, "location_free": rv.location_free,
           "species_accuracy": rv.species_accuracy,
           "anatomy_accuracy": rv.anatomy_accuracy,
           "text_accuracy": rv.text_accuracy,
           "composition_quality": rv.composition_quality,
           "findings": list(rv.findings),
           "correction_findings": list(rv.correction_findings)}
    (ART / f"review-{tag}-parsed.json").write_text(
        json.dumps(out, indent=1, ensure_ascii=False))
    print(f"{tag} review: S={out['species_accuracy']} "
          f"A={out['anatomy_accuracy']} T={out['text_accuracy']} "
          f"C={out['composition_quality']} passed={out['passed']} "
          f"locfree={out['location_free']} cor={len(out['correction_findings'])} "
          f"({time.time()-t0:.0f}s)", flush=True)
    for f in out["correction_findings"][:12]:
        print("  -", f[:170])
    for f in out["findings"][:6]:
        print("  note:", f[:170])


if __name__ == "__main__":
    main()
