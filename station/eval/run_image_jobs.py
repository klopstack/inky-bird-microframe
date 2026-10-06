#!/usr/bin/env python3
"""Wave 2b image jobs, STRICTLY SEQUENTIAL (shared image VRAM slot on monster).

T3  sensenova-u1    mechanics:   lighthouse, 1600x1200, 8-step fast LoRA
T4  sensenova-u1    plate:       real IBF plate prompt, 1200x1600, 8-step fast LoRA
T5  comfyui-flux    plate:       same plate prompt, 1216x1632, 28 steps

All calls: enhance=false (verbatim prompt passthrough; PE enhancement is a separate lever).
Artifacts + timings land in artifacts/jobs.json.
"""
from __future__ import annotations

import base64
import json
import struct
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE = "http://192.168.3.96:8080/v1"
ART = Path(__file__).resolve().parent / "artifacts"
PLATE_PROMPT = Path(__file__).resolve().parent.joinpath("prompt-plate-gen-attempt1.txt").read_text()


def png_or_jpeg_dims(b: bytes):
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", b[16:24])
    return None


def call(path: str, payload: dict, out: str, timeout: int = 1800) -> dict:
    req = urllib.request.Request(BASE + path, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json",
                                          "Authorization": "Bearer sk-noop"})
    t0 = time.time()
    try:
        body = json.load(urllib.request.urlopen(req, timeout=timeout))
    except urllib.error.HTTPError as e:
        rec = {"job": out, "ok": False, "elapsed_s": round(time.time() - t0, 1),
               "http": e.code, "error": e.read().decode(errors="replace")[:900]}
        print(rec["error"][:220], flush=True)
        return rec
    rec = {"job": out, "ok": True, "elapsed_s": round(time.time() - t0, 1)}
    item = body["data"][0]
    if item.get("b64_json"):
        img = base64.b64decode(item["b64_json"])
    elif item.get("url"):
        img = urllib.request.urlopen(item["url"], timeout=120).read()
    else:
        rec["ok"] = False
        rec["error"] = "no b64_json/url in data[0]"
        return rec
    ART.joinpath(out).write_bytes(img)
    rec.update(bytes=len(img), dims=list(png_or_jpeg_dims(img) or ()))
    print(f"{rec['job']}: OK {rec['elapsed_s']}s {rec['bytes']:>9,}B {rec['dims']}", flush=True)
    return rec


jobs = []
LIGHTHOUSE = ("Flat modern infographic illustration of a lighthouse on a rocky cliff at dusk, "
              "clean geometric vector style, limited pastel palette, no text, no watermark")

jobs.append(call("/v1/images/generations", {
    "model": "sensenova-u1", "prompt": LIGHTHOUSE,
    "size": "1600x1200", "steps": 8, "n": 1, "enhance": False}, "t3-u1-lighthouse-fast8.png"))

jobs.append(call("/v1/images/generations", {
    "model": "sensenova-u1", "prompt": PLATE_PROMPT,
    "size": "1200x1600", "steps": 8, "n": 1, "enhance": False}, "t4-u1-plate-fast8.png"))

jobs.append(call("/v1/images/generations", {
    "model": "comfyui-flux", "prompt": PLATE_PROMPT,
    "width": 1216, "height": 1632, "steps": 28, "n": 1}, "t5-flux-plate-s28.png"))

(ART / "jobs.json").write_text(json.dumps(jobs, indent=1))
print("chain done:", json.dumps([(j["job"], j["ok"]) for j in jobs]))
