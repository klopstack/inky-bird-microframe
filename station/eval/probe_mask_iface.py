#!/usr/bin/env python3
"""Interface hunt for the UPDATED adapter's mask parameter (2026-10-07).

The owner updated the inference-host adapter so edits can carry masks
("tested and works"); my pre-update `mask_url` text-field spec now 400s.
Try the plausible shapes SEQUENTIALLY, printing every response body
(the 400 bodies carry the adapter's complaint; a 200 = one billed
512^2 pass, warm model, acceptable):

  A  text field `mask_url` = http-url          (pre-update spec)
  B  text field `mask`     = http-url
  C  FILE part `mask`      = mask PNG bytes    (OpenAI-edits shape)

Prompt is the giant-circle demand; mask is ALL BLACK, so a compliant
adapter returns ~zero change. Any variant that 200s is analysed.
"""
from __future__ import annotations

import base64
import io
import json
import os
import sys

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from probe_alpha_mask import (ART, MASK_HOST, SZ,  # noqa: E402
                              png_bytes, post)
from test_hardmask import PROMPT, decode  # noqa: E402


def main() -> None:
    s = Image.open(os.path.join(ART, "exp-S.png")).convert("RGB").crop(
        ((1760 - SZ) // 2, (2368 - SZ) // 2,
         (1760 - SZ) // 2 + SZ, (2368 - SZ) // 2 + SZ))
    base = {"model": "qwen-image", "n": "1", "size": f"{SZ}x{SZ}",
            "prompt": PROMPT}
    url = f"{MASK_HOST}/m-black.png"
    attempts = [
        ("A: field mask_url=<url>",
         [("image", "canv.png", png_bytes(s))],
         {**base, "mask_url": url}),
        ("B: field mask=<url>",
         [("image", "canv.png", png_bytes(s))],
         {**base, "mask": url}),
        ("C: file part mask=<png bytes>",
         [("image", "canv.png", png_bytes(s)),
          ("mask", "m-black.png", png_bytes(Image.open(
              "/tmp/opencode/maskserv/m-black.png")))],
         base),
    ]
    for tag, files, fields in attempts:
        st, body = post(files, fields)
        head = body[:400].decode(errors="replace").replace("\n", " ")
        print(f"== {tag}\n   status={st} body[:400]={head}", flush=True)
        if st == 200:
            im = decode(body)
            a = list(im.resize((SZ, SZ)).convert("L").getdata())
            b = list(s.convert("L").getdata())
            gc = round(sum(1 for x, y in zip(a, b) if abs(x - y) > 20)
                       / len(a), 4)
            print(f"   >>> WINNER: global_change_frac={gc}", flush=True)
            im.save(os.path.join(ART, f"qwenpm-iface-{tag[0]}.png"))
            break


if __name__ == "__main__":
    main()
