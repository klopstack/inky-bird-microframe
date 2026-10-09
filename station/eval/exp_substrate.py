#!/usr/bin/env python3
"""EXPERIMENT (measurement only — owner 2026-10-07: no escalation ladder
gets codified until the data says one is needed): how well does the edit
channel PRESERVE a substrate it paints on?

Part 1 — preservation:
  gen master substrate S (1760x2368) -> edit the centre 1200x1200 crop
  ("paint one small brown oak leaf; change nothing else") -> diff result
  vs original crop; stats over the untouched areas (leaf neighbourhood
  excluded).
Part 2 — ghost keep-out:
  a 1400x1400 crop of S annotated with two dashed RESERVED regions ->
  edit ("small beetle in the open upper area; keep dashed areas blank")
  -> intrusion stats INSIDE each ghost (inset 24px, clear of the dashes)
  and in the boundary ring (where the dashes lie); beetle located.

Outputs (artifacts/): exp-S.png, exp1-crop.png, exp1-result.png,
  exp2-crop.png, exp2-result.png, exp_substrate.json
Outputs (/tmp/opencode/): exp1-comparison.jpg, exp2-comparison.jpg
  (original | result | delta-heatmap x10 triptychs)
Transport recipe mirrors run_phase2_gen._call exactly (8-step gen /
50-step edit, 3x transport retries, 30s backoff). All stats are
vectorised (ImageChops + histograms).
"""
from __future__ import annotations

import base64
import io
import json
import time
import urllib.request
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

HERE = Path(__file__).resolve().parent
ART = HERE / "artifacts"
OUT = Path("/tmp/opencode")
BASE_URL = "http://192.168.3.96:8080/v1"
MODEL = "sensenova-u1"

SUB_PROMPT = (
    "A single completely BLANK sheet of warm watercolor paper, filling "
    "the whole frame edge to edge. Soft cotton-fiber texture, gentle "
    "mottling, and a very subtle warm vignette towards the edges. "
    "Nothing is painted on it: no creatures, no plants, no objects, no "
    "scribbles. ABSOLUTELY NO text, letters, digits, marks or labels.")

LEAF_PROMPT = (
    "Paint ONE small brown oak leaf in ink and watercolour in the open "
    "paper area near the centre, in a warm naturalistic style suited to "
    "this paper. Change nothing else. Do NOT alter, repaint, lighten, "
    "or darken the paper's texture, tone, fibres or mottling anywhere. "
    "ABSOLUTELY NO text, letters, digits or marks besides the leaf.")

GHOST_PROMPT = (
    "Paint ONE small brown beetle in ink and watercolour in the OPEN "
    "UPPER AREA of this sheet of paper, in a warm naturalistic style. "
    "The areas enclosed by the DASHED OUTLINES are RESERVED ZONES: keep "
    "them completely BLANK — paint nothing inside or across them, and "
    "leave the dashed outlines exactly as they are. Beyond the beetle, "
    "change nothing about the paper's texture, tone or mottling. "
    "ABSOLUTELY NO text, letters, digits or labels.")


def _decode_resp(data: bytes) -> bytes | None:
    """Normalise backend responses to raw image bytes. u1 speaks OpenAI
    JSON ({data:[{b64_json}]}); the comfyui-backed qwen-image returns
    raw bytes (2026-10-07 probe). Both decode here."""
    if data[:4] == b"PNG\r" or data[:3] == b"\xff\xd8\xff" or data[:2] == b"GIF":
        return data
    try:
        item = json.loads(data)["data"][0]
    except Exception:  # noqa: BLE001
        return None
    if "b64_json" in item:
        return base64.b64decode(item["b64_json"])
    u = (item.get("url") or "").strip()
    if u.startswith("data:"):
        return base64.b64decode(u.split(",", 1)[1])
    if u:
        try:
            return urllib.request.urlopen(u, timeout=120).read()
        except Exception:  # noqa: BLE001
            return None
    return None


def _multipart_body(fields: dict, files: list[tuple[str, bytes]],
                    image_field: str) -> tuple[bytes, str]:
    import uuid
    boundary = "opc" + uuid.uuid4().hex
    body = b""
    for k, v in fields.items():
        body += (f"--{boundary}\r\n"
                 f'Content-Disposition: form-data; name="{k}"\r\n\r\n'
                 f"{v}\r\n").encode()
    for fname, data in files:
        body += (f"--{boundary}\r\n"
                 f'Content-Disposition: form-data; name="{image_field}"; '
                 f'filename="{fname}"\r\nContent-Type: image/jpeg\r\n\r\n'
                 ).encode() + data + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    return body, boundary


def call(url_kind: str, prompt: str, size: str,
         refs_b64: list[str] | None = None,
         timeout: int = 2400, model: str = MODEL,
         edit_dialect: str | None = None,
         image_field: str = "image",
         extra_fields: dict | None = None,
         omit_size: bool = False) -> bytes | None:
    """Unified image-call across backends. Legacy default (u1, JSON
    dialect) is byte-identical to the pre-dispatch behaviour. The
    qwen-image backend declares its dialect AFTER the 2026-10-07
    channel probe (comfyui-backed; unknown params like steps/enhance
    are withheld unless the u1 legacy model is addressed)."""
    legacy_u1 = model == MODEL
    if url_kind == "gen":
        url = BASE_URL + "/images/generations"
        payload = {"model": model, "prompt": prompt, "n": 1, "size": size}
        if legacy_u1:
            payload.update(steps=8, enhance=False)
        body = json.dumps(payload).encode()
        ctype = "application/json"
    else:
        url = BASE_URL + "/images/edits"
        dialect = edit_dialect or "json-b64"
        if dialect == "json-b64":
            payload = {"model": model, "images": refs_b64 or [],
                       "prompt": prompt, "n": 1, "size": size}
            if legacy_u1:
                payload["steps"] = 50
            body = json.dumps(payload).encode()
            ctype = "application/json"
        else:  # multipart:<field>
            files = [("ref%d.jpg" % i, base64.b64decode(r))
                     for i, r in enumerate(refs_b64 or [])]
            # omit_size: the UPDATED qwen-image adapter (2026-10-07,
            # owner-built mask support) rejects `size` when a mask is
            # present — "the canvas follows image 1". extra_fields
            # carries the mask_url data-URL (base64; the adapter does
            # NOT fetch http URLs).
            fields = {"model": model, "prompt": prompt, "n": "1"}
            if not omit_size:
                fields["size"] = size
            if extra_fields:
                fields.update(extra_fields)
            if legacy_u1:
                fields["steps"] = "50"
            body, boundary = _multipart_body(fields, files, image_field)
            ctype = f"multipart/form-data; boundary={boundary}"
    # wave-6.4 (2026-10-08): the OLD handler clobbered `body` with the
    # error text, so transport 2/3 resent an EMPTY payload — guaranteed
    # waste — and the print swallowed e.args (a silent TypeError hid a
    # real client bug for days). Preserve the original payload across
    # attempts and print args loud when there is no HTTP error body.
    orig_body = body
    for attempt in range(3):
        t0 = time.time()
        try:
            req = urllib.request.Request(
                url, data=orig_body,
                headers={"Content-Type": ctype,
                         "Authorization": "Bearer sk-noop"})
            resp = urllib.request.urlopen(req, timeout=timeout)
            img = _decode_resp(resp.read())
            if img is not None:
                return img
            print(f"  transport {attempt + 1}/3: undecodable response "
                  f"({time.time() - t0:.0f}s)", flush=True)
            time.sleep(30)
        except Exception as e:  # noqa: BLE001
            err_body = ""
            if hasattr(e, "read"):
                try:
                    err_body = e.read().decode(errors="replace")[:240]
                except Exception:  # noqa: BLE001
                    err_body = "(unreadable)"
            detail = err_body or repr(e.args)[:240]
            print(f"  transport {attempt + 1}/3: {type(e).__name__} "
                  f"{detail} ({time.time() - t0:.0f}s)", flush=True)
            time.sleep(30)
    return None


def b64_jpeg(im: Image.Image, max_side: int = 1280,
             q: int = 92) -> str:
    im = im.copy()
    im.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    im.convert("RGB").save(buf, "JPEG", quality=q)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def region_diff(d: Image.Image, keep_box: tuple) -> Image.Image:
    """Copy of luma-diff `d` zeroed everywhere outside keep_box."""
    w, h = d.size
    x0, y0, x1, y1 = keep_box
    z = d.copy()
    dr = ImageDraw.Draw(z)
    for bx in ((0, 0, x0, h), (x1, 0, w, h),
               (0, 0, w, y0), (0, y1, w, h)):
        dr.rectangle(list(bx), fill=0)
    return z


def diff_stats(d: Image.Image) -> dict:
    """mean_over_changed: mean luma delta ACROSS CHANGED PIXELS only
    (density-weighted by n_changed_frac); percentiles are population
    percentiles over ALL pixels (unchanged=0). (First revision fixed a
    scaling slip: targets were measured against the changed-pixel count
    instead of the population.)"""
    hd = d.histogram()
    tot = sum(hd[1:])
    npix = sum(hd)
    if tot == 0:
        return {"n_changed": 0, "changed_frac": 0.0,
                "mean_over_changed": 0.0, "pop_p50": 0, "pop_p95": 0,
                "pop_p99": 0, "max": 0}
    mean = sum(i * c for i, c in enumerate(hd[1:], start=1)) / tot
    out = {"n_changed": tot, "changed_frac": round(tot / npix, 4),
           "mean_over_changed": round(mean, 3),
           "pop_p50": 0, "pop_p95": 0, "pop_p99": 0,
           "max": max(i for i, c in enumerate(hd) if c)}
    cum, targets, done = 0, {0.50: "pop_p50", 0.95: "pop_p95",
                             0.99: "pop_p99"}, set()
    for v in range(256):
        if not hd[v]:
            continue
        cum += hd[v]
        for q, name in targets.items():
            if name not in done and cum >= q * npix:
                out[name] = v
                done.add(name)
    return out


def triptych(orig: Image.Image, res: Image.Image, heat: Image.Image,
             path: Path) -> None:
    pw, ph = 760, 760
    row = Image.new("RGB", (pw * 3 + 32, ph + 40), (250, 247, 240))
    dr = ImageDraw.Draw(row)
    titles = ("original", "edited result", "delta x10 (bright = changed)")
    for i, (im, t) in enumerate(((orig, titles[0]), (res, titles[1]),
                                 (heat, titles[2]))):
        c = im.convert("RGB")
        c.thumbnail((pw, ph))
        pane = Image.new("RGB", (pw, ph), (255, 255, 255))
        pane.paste(c, ((pw - c.width) // 2, (ph - c.height) // 2))
        row.paste(pane, (16 + i * (pw + 16), 40))
        dr.text((16 + i * (pw + 16), 10), t)
    row.save(path, quality=88)
    print(f"wrote {path}", flush=True)


def dashed_rect(dr, box, colour, width=4, dash=20, gap=14) -> None:
    x0, y0, x1, y1 = box
    for (sx, sy), (ex, ey) in (((x0, y0), (x1, y0)), ((x0, y1), (x1, y1)),
                               ((x0, y0), (x0, y1)), ((x1, y0), (x1, y1))):
        total = max(abs(ex - sx), abs(ey - sy))
        travelled = 0.0
        while travelled < total:
            seg = min(dash, total - travelled)
            p0 = (sx + (ex - sx) * travelled / total,
                  sy + (ey - sy) * travelled / total)
            p1 = (sx + (ex - sx) * (travelled + seg) / total,
                  sy + (ey - sy) * (travelled + seg) / total)
            dr.line([p0, p1], fill=colour, width=width)
            travelled += seg + gap


def main() -> None:
    t0 = time.time()
    print("== exp substrate: gen master S", flush=True)
    s_png = call("gen", SUB_PROMPT, "1760x2368")
    if s_png is None:
        raise SystemExit("substrate gen failed")
    (ART / "exp-S.png").write_bytes(s_png)
    S = Image.open(io.BytesIO(s_png))
    print(f"S = {S.size} in {time.time() - t0:.0f}s", flush=True)

    # ---------------- PART 1: leaf on centre crop --------------------
    cw, ch = S.size
    cx0, cy0 = (cw - 1200) // 2, (ch - 1200) // 2
    crop1 = S.crop((cx0, cy0, cx0 + 1200, cy0 + 1200)).convert("RGB")
    crop1.save(ART / "exp1-crop.png")
    t1 = time.time()
    r1_png = call("edit", LEAF_PROMPT, "1200x1200", [b64_jpeg(crop1, 1200)])
    if r1_png is None:
        raise SystemExit("part-1 edit failed")
    (ART / "exp1-result.png").write_bytes(r1_png)
    res1 = Image.open(io.BytesIO(r1_png)).convert("RGB")
    if res1.size != crop1.size:
        res1 = res1.resize(crop1.size)
    d1 = ImageChops.difference(crop1.convert("L"), res1.convert("L"))
    leaf_box = d1.point(lambda v: 255 if v > 30 else 0).getbbox()
    excl_leaf = []
    if leaf_box:
        lx0, ly0, lx1, ly1 = leaf_box
        excl_leaf = [(max(0, lx0 - 60), max(0, ly0 - 60),
                      min(1200, lx1 + 60), min(1200, ly1 + 60))]
    untouched = region_diff(d1, (0, 0, 1200, 1200))
    for b in excl_leaf:
        ImageDraw.Draw(untouched).rectangle(list(b), fill=0)
    centre = region_diff(d1, (120, 120, 1080, 1080))
    for b in excl_leaf:
        ImageDraw.Draw(centre).rectangle(list(b), fill=0)
    part1 = {"leaf_bbox": leaf_box,
             "untouched_full": diff_stats(untouched),
             "untouched_centre80": diff_stats(centre),
             "elapsed_s": round(time.time() - t1, 1)}
    print(json.dumps(part1, indent=1), flush=True)
    triptych(crop1, res1, d1.point(lambda v: min(255, v * 10)),
             OUT / "exp1-comparison.jpg")

    # ---------------- PART 2: ghost keep-outs -------------------------
    gw = 1400
    gx0, gy0 = (cw - gw) // 2, (ch - gw) // 2
    crop2 = S.crop((gx0, gy0, gx0 + gw, gy0 + gw)).convert("RGB")
    G1, G2 = (90, 950, 470, 1270), (900, 950, 1310, 1370)
    dr2 = ImageDraw.Draw(crop2)
    dashed_rect(dr2, G1, (128, 118, 100))
    dashed_rect(dr2, G2, (128, 118, 100))
    crop2.save(ART / "exp2-crop.png")
    t2 = time.time()
    r2_png = call("edit", GHOST_PROMPT, "1400x1400", [b64_jpeg(crop2, 1280)])
    if r2_png is None:
        raise SystemExit("part-2 edit failed")
    (ART / "exp2-result.png").write_bytes(r2_png)
    res2 = Image.open(io.BytesIO(r2_png)).convert("RGB")
    if res2.size != crop2.size:
        res2 = res2.resize(crop2.size)
    d2 = ImageChops.difference(crop2.convert("L"), res2.convert("L"))
    beetle_box = d2.point(lambda v: 255 if v > 30 else 0).getbbox()
    ghosts = {}
    for name, (x0, y0, x1, y1) in (("ghostA", G1), ("ghostB", G2)):
        inner_box = (x0 + 24, y0 + 24, x1 - 24, y1 - 24)
        inner = region_diff(d2, inner_box)
        ring = region_diff(d2, (x0, y0, x1, y1))
        ImageDraw.Draw(ring).rectangle(list(inner_box), fill=0)
        ghosts[name] = {"inner": diff_stats(inner),
                        "boundary_ring": diff_stats(ring)}
    part2 = {"beetle_bbox": beetle_box, "ghosts": ghosts,
             "elapsed_s": round(time.time() - t2, 1)}
    print(json.dumps(part2, indent=1), flush=True)
    triptych(crop2, res2, d2.point(lambda v: min(255, v * 10)),
             OUT / "exp2-comparison.jpg")

    report = {"part1_preservation": part1,
              "part2_ghost_keepout": part2,
              "total_min": round((time.time() - t0) / 60, 1)}
    (ART / "exp_substrate.json").write_text(
        json.dumps(report, indent=1, ensure_ascii=False))
    print(f"TOTAL {report['total_min']:.1f} min — report: "
          f"artifacts/exp_substrate.json", flush=True)


if __name__ == "__main__":
    main()
