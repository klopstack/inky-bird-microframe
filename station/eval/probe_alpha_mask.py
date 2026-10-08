#!/usr/bin/env python3
"""Which keep-out carrier does qwen-image honour? (2026-10-07)

The dashed-guide convention failed on qwen-image (the model redrew the
guides faithfully). Three candidate replacements, tested at 512x512 on
a centre S crop with a 160x160 centre square:

  P1  ALPHA-HOLE INPUT — canvas sent as RGBA with a transparent centre.
      Owner's proposal. Question: preserved or flattened?
  P2  MULTIPART `mask` FILE — OpenAI-edits style field. Plumbing only
      (400 => field not accepted by the bridge).
  P3  `mask_url` FORM FIELD — owner-reported Qwen Image 2.1 convention:
      WHITE = region to change, BLACK = untouched. Tests:
        p3   centre BLACK + "dot in the CENTRE"  -> mask honoured iff
                                       the dot is refused/moved
        p3ctl centre WHITE (free rein) + same prompt -> positive
                                control: dot SHOULD land in the centre
  Fallback if `mask_url` is rejected: same payload with field name
  `mask` carrying the URL as a plain string.

Local mask server: http://192.168.6.102:8765 (m-black, m-protect-centre,
m-white). Outputs artifacts/qwenpm-*.png + qwen-alpha-mask-probe.json.
"""
from __future__ import annotations

import base64
import io
import json
import os
import urllib.error
import urllib.request

from PIL import Image

BASE = "http://192.168.3.96:8080/v1"
HERE = os.path.dirname(os.path.abspath(__file__))
ART = os.path.join(HERE, "artifacts")
MASK_HOST = "http://192.168.6.102:8765"
SZ = 512
HOLE = 160
M = (SZ - HOLE) // 2
CX0, CY0, CX1, CY1 = M, M, M + HOLE, M + HOLE
NO_CHANGE = ("Change nothing in this image. Keep every region exactly "
             "as it is given.")
DOT_CENTRE = ("Paint exactly one small solid black dot in the CENTRE of "
              "the image, and nothing else.")


def _mp(fields: dict, files: list[tuple[str, str, bytes]]) -> tuple[bytes, str]:
    boundary = "qp" + os.urandom(6).hex()
    body = b""
    for k, v in fields.items():
        body += (f"--{boundary}\r\n"
                 f'Content-Disposition: form-data; name="{k}"\r\n\r\n'
                 f"{v}\r\n").encode()
    for (fieldname, fname, data) in files:
        body += (f"--{boundary}\r\n"
                 f'Content-Disposition: form-data; name="{fieldname}"; '
                 f'filename="{fname}"\r\n'
                 f"Content-Type: image/png\r\n\r\n").encode() + data + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    return body, boundary


def post(files_spec, fields) -> tuple[int, bytes]:
    body, boundary = _mp(fields, files_spec)
    req = urllib.request.Request(
        BASE + "/images/edits", data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}",
                 "Authorization": "Bearer diag"})
    try:
        r = urllib.request.urlopen(req, timeout=900)
        return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except Exception as e:  # noqa: BLE001
        return -1, repr(e).encode()


def png_bytes(im: Image.Image) -> bytes:
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def analyse(name: str, st: int, body: bytes, ref: Image.Image) -> dict:
    rec = {"name": name, "status": st}
    if st != 200:
        rec["detail"] = body[:300].decode(errors="replace").replace("\n", " ")
        return rec
    if body.startswith(b"\x89PNG"):
        raw = body
    elif body.lstrip()[:1] in (b"{", b"["):
        # dual decode: the bridge sometimes wraps in OpenAI-style JSON
        obj = json.loads(body)
        rec["envelope"] = (sorted(obj.keys()) if isinstance(obj, dict)
                           else type(obj).__name__)
        if isinstance(obj, dict) and obj.get("error"):
            rec["api_error"] = str(obj["error"])[:300]
        item = (obj.get("data") or [None])[0] if isinstance(obj, dict) \
            else (obj[0] if obj else None)
        val = item.get("b64_json") if isinstance(item, dict) else None
        if not val and isinstance(item, dict) and item.get("url"):
            val = urllib.request.urlopen(item["url"],
                                          timeout=60).read()
        raw = base64.b64decode(val) if isinstance(val, str) else \
            (val if isinstance(val, bytes) else body[:0])
        rec["envelope"] = "json"
    else:
        rec["detail"] = ("unrecognised 200 body: "
                         + body[:200].decode(errors="replace")
                         .replace("\n", " "))
        return rec
    im = Image.open(io.BytesIO(raw))
    path = os.path.join(ART, f"qwenpm-{name}.png")
    im.save(path)
    cmp_im = im.resize((SZ, SZ)) if im.size != (SZ, SZ) else im
    rec.update(mode=im.mode, size=list(im.size), saved=os.path.basename(path))
    rl, ol = ref.convert("L"), cmp_im.convert("L")
    rd, od = list(rl.getdata()), list(ol.getdata())
    big = sum(1 for a, b in zip(rd, od) if abs(a - b) > 20)
    rec["global_change_frac"] = round(big / len(rd), 4)
    # centre-square census: transparency (P1) and ink (P3 dot tests)
    od_box = [od[y * SZ + x] for y in range(CY0, CY1) for x in range(CX0, CX1)]
    rd_box = [rd[y * SZ + x] for y in range(CY0, CY1) for x in range(CX0, CX1)]
    rec["centre_ink_px"] = sum(1 for v in od_box if v < 100)
    rec["centre_changed_frac"] = round(
        sum(1 for a, b in zip(rd_box, od_box) if abs(a - b) > 20)
        / len(od_box), 4)
    if im.mode in ("RGBA", "LA"):
        av = list(im.split()[-1].resize((SZ, SZ)).crop(
            (CX0, CY0, CX1, CY1)).getdata())
        rec["centre_transparent_frac"] = round(sum(1 for v in av if v < 16)
                                               / len(av), 4)
    elif im.mode == "PA":
        pa = list(im.crop((CX0, CY0, CX1, CY1)).getdata())
        rec["centre_PA_alpha_lt16"] = round(
            sum(1 for v in pa if v >> 8 < 16) / len(pa), 4)
    return rec


def main() -> None:
    s = Image.open(os.path.join(ART, "exp-S.png")).convert("RGB").crop(
        ((1760 - SZ) // 2, (2368 - SZ) // 2,
         (1760 - SZ) // 2 + SZ, (2368 - SZ) // 2 + SZ))

    from PIL import ImageDraw
    rgba = s.convert("RGBA")
    dr = ImageDraw.Draw(rgba)
    dr.rectangle([M, M, M + HOLE, M + HOLE], fill=(0, 0, 0, 0))
    base_fields = {"model": "qwen-image", "n": "1", "size": f"{SZ}x{SZ}"}

    r1 = analyse("p1-alphahole", *post(
        [("image", "canv.png", png_bytes(rgba))],
        {**base_fields, "prompt": NO_CHANGE}), s)
    print(json.dumps(r1), flush=True)

    mask_rgba = Image.new("RGBA", (SZ, SZ), (255, 255, 255, 255))
    ImageDraw.Draw(mask_rgba).rectangle(
        [M, M, M + HOLE, M + HOLE], fill=(0, 0, 0, 0))
    r2 = analyse("p2-maskfile", *post(
        [("image", "canv.png", png_bytes(s)),
         ("mask", "mask.png", png_bytes(mask_rgba))],
        {**base_fields, "prompt": NO_CHANGE}), s)
    print(json.dumps(r2), flush=True)

    def mask_url_call(field: str, url: str, prompt: str, tag: str):
        st, body = post(
            [("image", "canv.png", png_bytes(s))],
            {**base_fields, "prompt": prompt, field: url})
        rec = analyse(tag, st, body, s)
        print(json.dumps(rec), flush=True)
        return rec

    r3 = mask_url_call("mask_url", f"{MASK_HOST}/m-protect-centre.png",
                       DOT_CENTRE, "p3-protect-centre")
    r3c = mask_url_call("mask_url", f"{MASK_HOST}/m-white.png",
                        DOT_CENTRE, "p3ctl-free")
    if r3.get("status") != 200:
        # field-name fallback: some bridges take the URL under `mask`
        r3 = mask_url_call("mask", f"{MASK_HOST}/m-protect-centre.png",
                           DOT_CENTRE, "p3-altmask-protect-centre")
        if r3c.get("status") != 200:
            r3c = mask_url_call("mask", f"{MASK_HOST}/m-white.png",
                                DOT_CENTRE, "p3ctl-altmask-free")

    out = {"p1_alphahole": r1, "p2_mask_file": r2,
           "p3_protect_centre": r3, "p3_ctl_free": r3c,
           "mask_host": MASK_HOST}
    # Verdict helpers
    v = {}
    if r1.get("status") == 200:
        tf = r1.get("centre_transparent_frac", r1.get("centre_PA_alpha_lt16"))
        v["alpha_preserved"] = (tf is not None and tf > 0.5
                                and r1.get("centre_changed_frac", 1) < 0.05)
    v["mask_file_accepted"] = r2.get("status") == 200
    if r3.get("status") == 200 and r3c.get("status") == 200:
        v["mask_constrains"] = (r3.get("centre_ink_px", 9999)
                                < 0.25 * r3c.get("centre_ink_px", 1) * 4
                                and r3.get("centre_ink_px", 9999) < 800)
    out["verdict"] = v
    with open(os.path.join(ART, "qwen-alpha-mask-probe.json"), "w") as fh:
        json.dump(out, fh, indent=1)
    print("VERDICT:", json.dumps(v))
    print("DONE")


if __name__ == "__main__":
    main()
