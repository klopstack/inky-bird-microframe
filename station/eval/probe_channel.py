#!/usr/bin/env python3
"""Channel discovery for the Qwen-Image backend swap (2026-10-07).

The owner swapped generation to Qwen Image under memory contention; the
/v1/models roster still lists the pre-swap seven models, so the channel
handle and payload dialect must be discovered, not assumed. u1 spoke a
JSON dialect ({"model", "prompt", "images": [b64, ...]}); a ComfyUI-style
bridge expects OpenAI multipart. Probe both, record the winner.

Output: artifacts/channel-probe.json + sample bytes for any success.
"""
from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.request

from PIL import Image

BASE = "http://192.168.3.96:8080/v1"
ART = os.path.join(os.path.dirname(os.path.abspath(__file__)), "artifacts")
S = os.path.join(ART, "exp-S.png")

# qwen-image first: the owner confirmed it is the intended handle (it was
# absent from the roster during the first probe round — that is why the
# earlier candidate sweep bounced).
CANDIDATES = ["qwen-image", "comfyui-flux"]


def post_json(path: str, payload: dict, timeout: int = 420):
    req = urllib.request.Request(
        BASE + path, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer diag"}, method="POST")
    try:
        r = urllib.request.urlopen(req, timeout=timeout)
        return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except Exception as e:  # noqa: BLE001
        return None, repr(e).encode()


def post_multipart(path: str, fields: dict, files: list,
                   timeout: int = 420):
    boundary = "qwp" + os.urandom(6).hex()
    body = b""
    for k, v in fields.items():
        body += (f"--{boundary}\r\nContent-Disposition: form-data; "
                 f'name="{k}"\r\n\r\n{v}\r\n').encode()
    for fname, ctype, data in files:
        body += (f"--{boundary}\r\nContent-Disposition: form-data; "
                 f"name=\"image[]\"; filename=\"{fname}\"\r\n"
                 f"Content-Type: {ctype}\r\n\r\n").encode() + data + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    req = urllib.request.Request(
        BASE + path, data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}",
                 "Authorization": "Bearer diag"})
    try:
        r = urllib.request.urlopen(req, timeout=timeout)
        return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except Exception as e:  # noqa: BLE001
        return None, repr(e).encode()


def to_png(st, body) -> bytes | None:
    if st != 200:
        return None
    if body[:4] == b"PNG\r" or body[:3] == b"\xff\xd8\xff":
        return body
    try:
        js = json.loads(body)
        item = js["data"][0]
        if "b64_json" in item:
            return base64.b64decode(item["b64_json"])
        if "image_url" in item:
            u = item["image_url"].get("url", "")
            if u.startswith("data:"):
                return base64.b64decode(u.split(",", 1)[1])
            r = urllib.request.urlopen(u, timeout=60)
            return r.read()
    except Exception:  # noqa: BLE001
        pass
    return None


def summarize(body: bytes) -> str:
    return body[:220].decode(errors="replace").replace("\n", " ")


def main() -> None:
    result = {"candidates_tried": {}, "winner": None,
              "edit_format": None, "samples": {}}

    # --- 1: find a handle that serves generations --------------------
    dot_prompt = ("A single small black ink dot in the centre of a "
                  "plain white square.")
    for model in CANDIDATES:
        st, body = post_json("/images/generations", {
            "model": model, "prompt": dot_prompt, "n": 1,
            "size": "512x512"})
        png = to_png(st, body)
        rec = {"status": st, "ok": png is not None}
        if png is None:
            rec["detail"] = summarize(body)
        result["candidates_tried"]["gen:" + model] = rec
        print(f"GEN {model}: status={st} "
              f"{'OK bytes=%d' % len(png) if png else summarize(body)}",
              flush=True)
        if png is not None:
            result["winner"] = model
            path = os.path.join(ART, "chanprobe-gen-sample.png")
            open(path, "wb").write(png)
            result["samples"]["gen"] = path
            break

    if result["winner"] is None:
        json.dump(result, open(os.path.join(ART, "channel-probe.json"), "w"),
                  indent=1)
        print("CHANNEL_PROBE_NO_WINNER", flush=True)
        raise SystemExit(1)

    model = result["winner"]

    # --- 2: discover the EDIT dialect ---------------------------------
    # Four formulations, first success wins:
    #  a) u1 dialect: JSON body with a base64 "images" list
    #  b) OpenAI multipart, field name "image" (standard spec)
    #  c) llama-swap-ish multipart, field name "image[]"
    #  d) multipart with TWO image fields (multi-image conditioning,
    #     the shape the pilot's ref-conditioned stages actually need)
    img = Image.open(S).convert("RGB").resize((320, 320))
    jb = os.path.join(ART, "chanprobe-input.jpg")
    img.save(jb, quality=92)
    raw = open(jb, "rb").read()
    edit_prompt = "Change nothing in this image."

    attempts = [
        ("json-b64-list", None),
        ("multipart:image", ("image", "image/jpeg", raw)),
        ("multipart:image[]", ("image[]", "image/jpeg", raw)),
        ("multipart:2x-image", "pair"),
    ]
    result["edit_format"] = "UNDISCOVERED"
    for tag, spec in attempts:
        if result["edit_format"] != "UNDISCOVERED":
            break
        if spec is None:
            st, body = post_json("/images/edits", {
                "model": model, "prompt": edit_prompt, "n": 1,
                "size": "320x320",
                "images": [base64.b64encode(raw).decode()]})
        elif spec == "pair":
            st, body = post_multipart(
                "/images/edits",
                {"model": model, "prompt": edit_prompt, "n": "1",
                 "size": "320x320"},
                [("input.jpg", "image/jpeg", raw),
                 ("ref.jpg", "image/jpeg", raw)])
        else:
            st, body = post_multipart(
                "/images/edits",
                {"model": model, "prompt": edit_prompt, "n": "1",
                 "size": "320x320"},
                [spec])
        png = to_png(st, body)
        rec = {"status": st, "ok": png is not None}
        if png is None:
            rec["detail"] = summarize(body)
        result["candidates_tried"]["edit-" + tag + ":" + model] = rec
        print(f"EDIT {tag} {model}: status={st} "
              f"{'OK' if png else summarize(body)}", flush=True)
        if png is not None:
            result["edit_format"] = tag
            result["samples"]["edit"] = "chanprobe-edit-sample.png"
            open(os.path.join(ART, result["samples"]["edit"]),
                 "wb").write(png)

    json.dump(result, open(os.path.join(ART, "channel-probe.json"), "w"),
              indent=1)
    print("CHANNEL_PROBE_DONE winner=%s edit_format=%s"
          % (model, result["edit_format"]), flush=True)


if __name__ == "__main__":
    main()
