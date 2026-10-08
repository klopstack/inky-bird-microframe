#!/usr/bin/env python3
"""Wing pattern-fidelity detector (2026-10-07, wave-6.2).

Defect under watch: the old grammar demanded a SOLID pale leading-edge
panel (species-absent — a downy's wing whites exist only as discrete
spots on dark feathers; outer primaries dusky) plus buff/tan primary
tip pigment (species-absent). The owner's in-flight reference photo
(web-downy-wingflight-dev.jpg, DEV-CLASS) is the adjudication ground
truth. One Qwen3.8 vision call, three YES/NO readings, JSON-only.
Prototype for the production gate; scope: wing study assets only.
"""
from __future__ import annotations

import base64
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import Image  # noqa: E402
from qc_checks import _parse_model_json, _post_json, CHAT_MODEL  # noqa: E402

SYSTEM = (
    "You are an expert birder and illustrator examining a painted study "
    "of a spread bird wing. Assess ONLY pattern fidelity. Respond with "
    "ONLY a JSON object:\n"
    '{"solid_panel": {"present": true|false, "note": "max 12 words"}, '
    '"buff_tips": {"present": true|false, "note": "max 12 words"}, '
    '"spot_gradient_ok": true|false, '
    '"subject_is_wing_only": true|false, "notes": "max 25 words"}\n'
    "Definitions: solid_panel = a CONTINUOUS pale or white area (a panel "
    "or patch substantially larger than any individual spot) anywhere on "
    "the wing; discrete spots and short bars are NOT panels. buff_tips = "
    "buff, tan, cream or rusty pigment ON FEATHER TIPS (shaft spot "
    "colour is not a tip). spot_gradient_ok = the white spots grow "
    "smaller and sparser toward the longest, outer feathers. "
    "subject_is_wing_only = the image depicts ONLY a single isolated "
    "wing: no bird body, head, bill, tail, legs or other creature, no "
    "perch.")


def wing_pattern_probe(path: str, max_side: int = 1024) -> dict:
    im = Image.open(str(path)).convert("RGB")
    im.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    raw = _post_json({
        "model": CHAT_MODEL, "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": [
                {"type": "image_url",
                 "image_url": {"url": "data:image/png;base64," + b64}},
                {"type": "text",
                 "text": "Assess this wing study. Answer with the JSON "
                         "object only."}]},
        ]})
    return _parse_model_json(raw)


if __name__ == "__main__":
    p = sys.argv[1] if len(sys.argv) > 1 else "artifacts/pilot-wing.png"
    print(json.dumps(wing_pattern_probe(p), indent=1))
