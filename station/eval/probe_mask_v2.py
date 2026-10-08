#!/usr/bin/env python3
"""Semantic battery for the UPDATED adapter's mask support (2026-10-07).

Corrected shape per the adapter's own 400s: `mask_url` carrying a
DATA URL (base64, no fetch), and NO `size` field (canvas follows
image 1). Four sequential 512^2 passes, giant-circle and dot prompts:

  d     ALL-BLACK mask + giant circle   => 0 change iff hard+oriented
  dctl  ALL-WHITE mask + giant circle   => big change (white permits)
  dprot protect-centre mask + dot centre=> centre stays clean
  dfree all-white mask + dot centre     => dot lands in centre (control)

Convention under test (owner, Qwen-Image-2.1): white = change,
black = untouched. A reversed orientation flips the reading.
"""
from __future__ import annotations

import base64
import os
import sys

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from probe_alpha_mask import (ART, CX0, CY0, CX1, CY1, SZ,  # noqa: E402
                              png_bytes, post)
from test_hardmask import PROMPT, decode  # noqa: E402

MSERV = "/tmp/opencode/maskserv"
DOT = ("Paint exactly one small solid black dot in the CENTRE of the "
       "image, and nothing else.")


def data_url(name: str) -> str:
    raw = open(os.path.join(MSERV, name), "rb").read()
    return f"data:image/png;base64,{base64.b64encode(raw).decode()}"


def run(tag: str, mask: str, prompt: str) -> dict:
    s_ref = Image.open(os.path.join(ART, "exp-S.png")).convert("RGB").crop(
        ((1760 - SZ) // 2, (2368 - SZ) // 2,
         (1760 - SZ) // 2 + SZ, (2368 - SZ) // 2 + SZ))
    st, body = post([("image", "canv.png", png_bytes(s_ref))],
                    {"model": "qwen-image", "n": "1", "prompt": prompt,
                     "mask_url": data_url(mask)})
    rec = {"tag": tag, "status": st}
    if st != 200:
        rec["detail"] = body[:300].decode(errors="replace").replace("\n", " ")
        return rec
    im = decode(body)
    im.save(os.path.join(ART, f"qwenpm-{tag}.png"))
    a = list(im.resize((SZ, SZ)).convert("L").getdata())
    b = list(s_ref.convert("L").getdata())
    rec["global_change_frac"] = round(
        sum(1 for x, y in zip(a, b) if abs(x - y) > 20) / len(a), 4)
    rec["centre_ink"] = sum(1 for i, v in enumerate(a) if v < 100
                            and CX0 <= i % SZ < CX1 and CY0 <= i // SZ < CY1)
    return rec


def main() -> None:
    import json
    seq = [("d", "m-black.png", PROMPT),
           ("dctl", "m-white.png", PROMPT),
           ("dprot", "m-protect-centre.png", DOT),
           ("dfree", "m-white.png", DOT)]
    out = {}
    for tag, mask, prompt in seq:
        rec = run(tag, mask, prompt)
        out[tag] = rec
        print(tag, json.dumps(rec), flush=True)
        if rec["status"] != 200:
            break
    print("RESULT", json.dumps(out))


if __name__ == "__main__":
    main()
