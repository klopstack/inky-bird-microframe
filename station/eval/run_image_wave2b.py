#!/usr/bin/env python3
"""Plate matrix (wave 2b-final), sequential (one image VRAM slot on monster):
  t4  sensenova-u1          real IBF plate prompt, 1200x1600, 8-step fast path
  t6  sensenova-infographic same, V3 finetune (weights provisioned by owner 2026-10-06)
  t5  comfyui-flux          same, 1216x1632, 28 steps (control, txt2img only)
Each job carries a 30-min budget (model load/swap included). Note: the first runs of the
session hit transient 404s from a live llama-swap redeploy mid-session (owner-confirmed)."""
from __future__ import annotations

import base64
import json
import struct
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE = "http://192.168.3.96:8080/v1"
HERE = Path(__file__).resolve().parent
ART = HERE / "artifacts"
PLATE = HERE.joinpath("prompt-plate-gen-attempt1.txt").read_text()
LIGHTHOUSE = ("Flat modern infographic illustration of a lighthouse on a rocky cliff at dusk, "
              "clean geometric vector style, limited pastel palette, no text, no watermark")


def statuses() -> dict:
    req = urllib.request.Request(BASE + "/models", headers={"Authorization": "Bearer probe"})
    d = json.load(urllib.request.urlopen(req, timeout=30))
    return {m["id"]: m["status"]["value"] for m in d["data"]}


def call(payload: dict, out: str, timeout: int = 1800) -> dict:
    req = urllib.request.Request(BASE + "/images/generations",
                                 data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json",
                                          "Authorization": "Bearer sk-noop"})
    t0 = time.time()
    try:
        body = json.load(urllib.request.urlopen(req, timeout=timeout))
    except urllib.error.HTTPError as e:
        rec = {"job": out, "ok": False, "elapsed_s": round(time.time() - t0, 1),
               "http": e.code, "error": e.read().decode(errors="replace")[:900]}
        print(rec, flush=True)
        return rec
    except Exception as e:  # timeouts etc.
        rec = {"job": out, "ok": False, "elapsed_s": round(time.time() - t0, 1), "error": repr(e)}
        print(rec, flush=True)
        return rec
    item = body["data"][0]
    img = base64.b64decode(item["b64_json"]) if item.get("b64_json") else b""
    rec = {"job": out, "ok": True, "elapsed_s": round(time.time() - t0, 1), "bytes": len(img)}
    if img:
        ART.joinpath(out).write_bytes(img)
        if img[:8] == b"\x89PNG\r\n\x1a\n":
            rec["dims"] = list(struct.unpack(">II", img[16:24]))
        print(f"{out}: OK {rec['elapsed_s']}s {len(img):,}B {rec.get('dims')}", flush=True)
    else:
        rec["ok"] = False
        rec["error"] = "no image data"
        print(rec, flush=True)
    return rec


def wait_loaded(model: str, patience_s: int = 1500) -> bool:
    deadline = time.time() + patience_s
    while time.time() < deadline:
        try:
            st = statuses().get(model)
        except Exception:
            st = None
        print(f"waiting… {model}={st}", flush=True)
        if st == "loaded":
            return True
        time.sleep(20)
    return False


# Soft wait: a load may already be in flight. Fire the jobs regardless — each has a
# 30-min budget and can trigger its own model load/swap.
if not wait_loaded("sensenova-u1", patience_s=600):
    print("note: u1 not confirmed loaded after soft wait; firing anyway (self-trigger).", flush=True)

# Plate matrix, sequential (one VRAM slot). Three engines x the real IBF plate prompt.
# infographic: fast-8 first as a mechanical signal; a 50-step pass follows if quality is weak
# (the V3 finetune may not be paired with the 8-step LoRA fast path).
jobs: list[dict] = []
jobs.append(call({"model": "sensenova-u1", "prompt": PLATE,
                  "size": "1200x1600", "steps": 8, "n": 1, "enhance": False},
                 "t4-u1-plate-fast8.png"))
jobs.append(call({"model": "sensenova-infographic", "prompt": PLATE,
                  "size": "1200x1600", "steps": 8, "n": 1, "enhance": False},
                 "t6-infographic-plate-fast8.png"))
# FLUX may be evicted by the SenseNova runs; the request itself triggers reload (patient timeout).
jobs.append(call({"model": "comfyui-flux", "prompt": PLATE,
                  "width": 1216, "height": 1632, "steps": 28, "n": 1},
                 "t5-flux-plate-s28.png"))

(ART / "jobs-wave2b.json").write_text(json.dumps(jobs, indent=1))
print("done:", [(j["job"], j["ok"]) for j in jobs], flush=True)
