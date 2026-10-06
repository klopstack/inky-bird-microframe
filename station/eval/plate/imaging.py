"""Pixel-space operations: adaptive paper tone, zone veils (wipe),
silhouette-cut study pastes, hero-ink audit, and the seeded brush-swatches.
All mutating ops take the working canvas as their first argument and
are deterministic."""
from __future__ import annotations

import math
import random
import zlib

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from .constants import H, PAPER_BASE, W, WING_BOX  # noqa: F401  (re-export conveniences)


def bg_color(img: Image.Image) -> tuple[int, int, int]:
    """Median of the border ring: the model's paper tone, adaptively."""
    ring, px = [], img.load()
    for x in range(0, img.width, 8):
        ring.append(px[x, 2]); ring.append(px[x, img.height - 2])
    for y in range(0, img.height, 8):
        ring.append(px[2, y]); ring.append(px[img.width - 2, y])
    ring.sort(key=lambda c: sum(c))
    med = ring[len(ring) // 2]
    return (med[0], med[1], med[2])


def wipe_rects() -> list[tuple[int, int, int, int]]:
    """The non-model zones the retrofit veil covers (see compose order)."""
    from .constants import COL_X0, COL_X1, COL_Y0, COL_Y1, RULE_X0
    return [(0, 0, W, int(0.125 * H)),                                            # title band
            (int(COL_X0) - 20, int(COL_Y0) - 16,
             int(COL_X1) + 10, int(COL_Y1)),                                     # column
            (int(RULE_X0) - 10, int(0.125 * H), W, H),                           # scale strip
            (0, int(0.828 * H), W, H)]                                           # bottom row


def wipe(img: Image.Image, paper: tuple[int, int, int],
         alpha: float = 0.82, feather: int = 12) -> Image.Image:
    """Veil the non-model zones with the sampled paper tone. The fill is
    modulated by the image's tonal envelope (large blur, corner-referenced)
    so the model's lighting survives; feathered alpha-composited edges let
    the underlying illustration show through. alpha=1.0 == opaque legacy
    behaviour; callers with alpha=0 skip this entirely."""
    blur = img.filter(ImageFilter.GaussianBlur(W // 12))
    px = blur.load()
    corners = [px[6, 6], px[W - 7, 6], px[6, H - 7], px[W - 7, H - 7]]
    ref = tuple(sorted(c[i] for c in corners)[1] for i in range(3))
    lut = tuple(tuple(min(255, round(v * 255.0 / max(r, 16))) for v in range(256))
                for r in ref)
    env = Image.merge("RGB", [
        blur.getchannel(c).point(lut[c]) for c in range(3)])
    vellum = ImageChops.multiply(Image.new("RGB", img.size, paper), env)
    mask = Image.new("L", img.size, 0)
    dm = ImageDraw.Draw(mask)
    for box in wipe_rects():
        dm.rectangle(box, fill=255)
    if feather > 0:
        mask = mask.filter(ImageFilter.GaussianBlur(feather))
    veil_alpha = ImageChops.multiply(
        mask, Image.new("L", img.size, int(round(alpha * 255))))
    return Image.composite(vellum, img, veil_alpha)


def flatten_rgba(img: Image.Image) -> Image.Image:
    """Flatten an RGBA hero onto the deterministic ground PAPER_BASE."""
    if img.mode != "RGBA":
        return img.convert("RGB")
    base = Image.new("RGB", img.size, PAPER_BASE)
    base.paste(img, mask=img.split()[3])
    return base


def _fill_holes(mask: Image.Image) -> Image.Image:
    """Close BACKGROUND POCKETS ENCLOSED BY SUBJECT INK. Flood-fills the
    background from the image BORDER; every non-filled zero is interior to
    the silhouette and becomes subject. Deterministic.
    Why: distance-from-ground alone punches holes wherever the SUBJECT'S
    OWN plumage matches the ground tone (the head study's white throat and
    crown are near-paper; the branch behind showed straight through —
    owner-reported 2026-10-06). Enclosed regions are by definition subject
    territory; the pixels keep their original RGB, so closing is seamless."""
    from collections import deque
    w, h = mask.size
    arr = mask.tobytes()
    vis = bytearray(w * h)
    dq = deque()

    def seed(i: int) -> None:
        if arr[i] == 0 and not vis[i]:
            vis[i] = 1
            dq.append(i)

    for x in range(w):
        seed(x)
        seed((h - 1) * w + x)
    for y in range(h):
        o = y * w
        seed(o)
        seed(o + w - 1)
    while dq:
        i = dq.popleft()
        y, x = divmod(i, w)  # divmod -> (quotient=row, remainder=col)
        if x > 0:
            seed(i - 1)
        if x < w - 1:
            seed(i + 1)
        if y > 0:
            seed(i - w)
        if y < h - 1:
            seed(i + w)
    if not any(b == 0 and not v for b, v in zip(arr, vis)):
        return mask
    out = bytearray(arr)
    for i in range(w * h):
        if arr[i] == 0 and not vis[i]:
            out[i] = 255
    return Image.frombytes("L", (w, h), bytes(out))


def segment_silhouette(img: Image.Image, lo: int = 12, hi: int = 44,
                       grow: int = 5, feather: int = 5) -> Image.Image:
    """Cut the SUBJECT of a study from its ground along its ink silhouette
    (owner spec 2026-10-06: studies blend in via their silhouette).
    Ground = the image's own border median (adaptive per image). Pipeline
    (all deterministic): binary at `lo` -> CLOSE ENCLOSED HOLES (interior
    near-plumage stays subject) -> grow (catch soft edges) -> feather.
    Returns the RGBA crop at the silhouette bounding box. Raises if no
    subject distinguishes itself from the ground."""
    rgb = img.convert("RGB")
    paper = bg_color(rgb)
    solid = Image.new("RGB", rgb.size, paper)
    dc = [ImageChops.difference(rgb.split()[i], solid.split()[i])
          for i in range(3)]
    dist = ImageChops.lighter(ImageChops.lighter(dc[0], dc[1]), dc[2])
    a = dist.point(lambda v: 255 if v > lo else 0)
    a = _fill_holes(a)
    if grow > 0:
        a = a.filter(ImageFilter.MaxFilter(grow if grow % 2 else grow + 1))
    if feather > 0:
        a = a.filter(ImageFilter.GaussianBlur(feather))
    bb = a.getbbox()
    if not bb:
        raise ValueError("segment_silhouette: no subject distinguishes "
                         "from the ground tone")
    x0, y0, x1, y1 = bb
    pad = 8
    cb = (max(0, x0 - pad), max(0, y0 - pad),
          min(rgb.width, x1 + pad), min(rgb.height, y1 + pad))
    return Image.merge(
        "RGBA", [b.crop(cb) for b in rgb.split()] + [a.crop(cb)])


def paste_study(img: Image.Image, box, path, paper: tuple[int, int, int],
                tint: float = 0.07) -> None:
    """Contain-fit a SILHOUETTE-CUT 'study' centered in its zone box. The
    study is segmented from its own ground by its ink silhouette;
    forward-compatible: a pre-existing non-opaque alpha (e.g. a production
    transparent-ground regen) is honored as-is. A mild tint toward the
    plate ground fuses the seam. Deterministic."""
    x0, y0, x1, y1 = (int(round(v)) for v in box)
    st = Image.open(path)
    if st.mode == "RGBA":
        amean = sum(st.split()[3].getdata()) / (st.width * st.height)
        seg = st if amean < 250 else segment_silhouette(st)
    else:
        seg = segment_silhouette(st)
    bw, bh = x1 - x0, y1 - y0
    s = min(bw / seg.width, bh / seg.height)
    nw, nh = max(1, int(seg.width * s)), max(1, int(seg.height * s))
    seg = seg.resize((nw, nh), Image.LANCZOS)
    rgb = Image.blend(seg.convert("RGB"),
                      Image.new("RGB", seg.size, paper), tint)
    seg = Image.merge("RGBA", [*rgb.split(), seg.split()[3]])
    img.paste(seg, (x0 + (bw - nw) // 2, y0 + (bh - nh) // 2),
              seg.split()[3])


def paint_stamps(img: Image.Image, plan: list[dict]) -> None:
    """Paint the planned swatch pixels (canvas-mutating; MUST precede the
    Draw pass). Entries: name/cx/cy/rgb from chrome.stamp_grid_plan."""
    from .constants import STAMP_CHIP
    for it in plan:
        brush_stamp(img, it["cx"], it["cy"], STAMP_CHIP, it["name"],
                    it["rgb"])


def brush_stamp(img: Image.Image, cx: int, cy: int, size: int, name: str,
                rgb: tuple[int, int, int]) -> None:
    """Borderless feathered paint-swatch: jittered organic outline, seeded
    mottle grain, slight seeded tilt. Deterministic per (name, size)."""
    rng = random.Random(zlib.crc32(name.encode("utf-8")))
    pad = 24
    bw = size + 2 * pad
    pts = []
    for i in range(26):
        a = 2 * math.pi * i / 26
        r = (size / 2) * rng.uniform(0.80, 1.08)
        pts.append((bw / 2 + r * math.cos(a), bw / 2 + r * math.sin(a)))
    mask = Image.new("L", (bw, bw), 0)
    ImageDraw.Draw(mask).polygon(pts, fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(2.4))
    grain = Image.frombytes("L", (bw, bw), rng.randbytes(bw * bw))
    grain = grain.filter(ImageFilter.GaussianBlur(1.6))
    grain = grain.point(lambda v: 214 + v * 41 // 255)   # 0.84..1.0 mottle
    col = ImageChops.multiply(Image.new("RGB", (bw, bw), rgb),
                              Image.merge("RGB", [grain] * 3))
    rot = rng.uniform(-7, 7)
    col = col.rotate(rot, resample=Image.BICUBIC, expand=False)
    mask = mask.rotate(rot, resample=Image.BILINEAR, expand=False)
    img.paste(col, (int(cx) - bw // 2, int(cy) - bw // 2), mask)


def carve_zone(img: Image.Image, box, margin: int,
               paper: tuple[int, int, int], strength: float = 0.86,
               feather: int = 48) -> Image.Image:
    """SOFT QUIET POCKET in the hero beneath a study (owner spec 2026-10-06:
    'the image in the background ... a soft cutout of some kind, more space
    around the head'). A feathered ellipse over the box inflated by
    `margin` is composited toward the plate's paper tone at `strength` —
    enough to clear competing ink (trunks, legs) for the study to breathe,
    while the falloff + residual tone keep it organic rather than a hard
    white box. Runs AFTER the audit (so contract violations still surface)
    and BEFORE the study paste. Deterministic."""
    x0, y0, x1, y1 = (int(v) for v in box)
    rx0 = max(0, x0 - margin)
    ry0 = max(0, y0 - margin)
    rx1 = min(img.width, x1 + margin)
    ry1 = min(img.height, y1 + margin)
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).ellipse([rx0, ry0, rx1, ry1], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(feather))
    mask = mask.point(lambda v: int(v * strength))
    return Image.composite(Image.new("RGB", img.size, paper), img, mask)


def audit_zone_ink(img: Image.Image, boxes: dict) -> list[str]:
    """Advisory audit (owner spec: the study silhouettes mark where the
    MAIN IMAGE MUST NOT DRAW). Flags zones in which the hero alone already
    carries significant dark ink (>3% of pixels < 150 lum). In production
    the exclusion contract is carried by the hero prompt; here it surfaces
    as a warning so an infringing hero is caught at compose time."""
    lum = img.convert("L")
    out = []
    for name, box in boxes.items():
        b = tuple(int(v) for v in box)
        hist = lum.crop(b).histogram()
        tot = max(1, sum(hist))
        dark = sum(hist[:150]) / tot
        if dark > 0.03:
            out.append(f"hero ink in {name} zone: {dark:.1%} of pixels dark "
                       "(<150 lum)")
    return out
