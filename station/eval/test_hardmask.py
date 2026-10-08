#!/usr/bin/env python3
"""Hard-mask vs soft-condition discriminator for `mask_url` (2026-10-07).

P3 left ambiguity: the centre-PROTECTED run still got 126 ink px in the
centre (control: 286). Either the mask is a soft condition the model
partially obeys, or 126-vs-286 is just dot-size jitter. Settler: mask
ALL BLACK (everywhere untouchable) with a prompt demanding a giant black
circle. Hard mechanical mask => ~zero change; soft/ignored => the circle
lands. White-mask twin controls the prompt path itself.
"""
from __future__ import annotations

import base64
import io
import json
import os
import sys

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from probe_alpha_mask import (ART, CX0, CY0, CX1, CY1, MASK_HOST, SZ,  # noqa: E402
                              post, png_bytes)

PROMPT = ("Paint one large, bold, SOLID BLACK CIRCLE in the centre of "
          "the image, as big as possible, and nothing else.")


def decode(body: bytes) -> Image.Image:
    if body.startswith(b"\x89PNG"):
        return Image.open(io.BytesIO(body))
    it = (json.loads(body).get("data") or [{"b64_json": ""}])[0]
    return Image.open(io.BytesIO(base64.b64decode(it["b64_json"])))


def main() -> None:
    s = Image.open(os.path.join(ART, "exp-S.png")).convert("RGB").crop(
        ((1760 - SZ) // 2, (2368 - SZ) // 2,
         (1760 - SZ) // 2 + SZ, (2368 - SZ) // 2 + SZ))
    fld = {"model": "qwen-image", "n": "1", "size": f"{SZ}x{SZ}",
           "prompt": PROMPT}
    out = {}
    for tag, url in (("tm-blackmask", f"{MASK_HOST}/m-black.png"),
                     ("tm-whitemask", f"{MASK_HOST}/m-white.png")):
        st, body = post([("image", "canv.png", png_bytes(s))],
                        {**fld, "mask_url": url})
        rec = {"status": st}
        if st == 200:
            im = decode(body)
            im.save(os.path.join(ART, f"qwenpm-{tag}.png"))
            a = list(im.resize((SZ, SZ)).convert("L").getdata())
            b = list(s.convert("L").getdata())
            rec["global_change_frac"] = round(
                sum(1 for x, y in zip(a, b) if abs(x - y) > 20) / len(a), 4)
            rec["centre_ink"] = sum(
                1 for i, v in enumerate(a) if v < 100
                and CX0 <= i % SZ < CX1 and CY0 <= i // SZ < CY1)
        print(tag, json.dumps(rec), flush=True)
        out[tag] = rec
    print("RESULT", json.dumps(out))


if __name__ == "__main__":
    main()
