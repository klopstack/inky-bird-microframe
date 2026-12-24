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
    """Dominant GROUND tone of the border ring, taken from its BRIGHT
    CLUSTER (the true paper). A plain border median is dragged down by
    edge vignette/shadow, which makes segmentation read the whole darkening
    gradient as subject — a card-like halo behind the study (repair,
    wave 5.4). Falls back to the plain median when no bright cluster exists
    (e.g. a dark subject runs to the border)."""
    ring, px = [], img.load()
    for x in range(0, img.width, 8):
        ring.append(px[x, 2]); ring.append(px[x, img.height - 2])
    for y in range(0, img.height, 8):
        ring.append(px[2, y]); ring.append(px[img.width - 2, y])
    top = max(map(sum, ring))
    cluster = [c for c in ring if top - sum(c) <= 24]
    pool = cluster if len(cluster) >= max(4, len(ring) // 10) else ring
    pool.sort(key=lambda c: sum(c))
    med = pool[len(pool) // 2]
    return (med[0], med[1], med[2])


def wipe_rects() -> list[tuple[int, int, int, int]]:
    """The non-model zones the retrofit veil covers (see compose order)."""
    from .constants import COL_X0, COL_X1, COL_Y0, COL_Y1, RULE_X0
    return [(0, 0, W, int(0.125 * H)),                                            # title band
            (int(COL_X0) - 20, int(COL_Y0) - 16,
             int(COL_X1) + 10, int(COL_Y1)),                                     # column
            (int(RULE_X0) - 10, int(0.125 * H), W, H),                           # scale strip
            (0, int(0.778 * H), W, H)]                                           # bottom row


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


def match_paper(img: Image.Image, src_bg: tuple[int, int, int],
                dst_bg: tuple[int, int, int]) -> Image.Image:
    """WHITE-BALANCE the image's ground (src_bg) onto the plate's exact
    page colour (dst_bg): per-channel multiplicative transfer via 256-entry
    LUTs. Ground pixels land EXACTLY on the plate paper, ink stays ink,
    midtones warm into the page palette (classic tone unification).
    Deterministic. (Owner 2026-10-06: the paper showing around a study
    must be exactly the page colour.)"""
    tabs = []
    for dst, src in zip(dst_bg, src_bg):
        c = (dst / src) if src > 1 else 1.0
        tabs.append([min(255, int(round(v * c))) for v in range(256)])
    r, g, b = (band.point(tab) for band, tab in zip(img.convert("RGB").split(),
                                                    tabs))
    return Image.merge("RGB", [r, g, b])


def segment_silhouette(img: Image.Image, lo: int = 12, hi: int = 44,
                       grow: int = 5, feather: int = 5) -> Image.Image:
    """Cut the SUBJECT of a study from its ground along its ink silhouette
    (owner spec 2026-10-06: studies blend in via their silhouette).
    Ground = the image's own paper (adaptive, vignette-proof via
    bg_color's bright cluster; match_paper has already recoloured the
    study onto the exact page colour, so any residual ground-tone veil
    lands inside the page palette). Alpha is a LINEAR RAMP on max-channel
    distance-from-ground between `lo` and `hi`: faint pencil earns graded
    partial alpha — present enough to matter, transparent enough to
    blend. Crucially, ANY nonzero alpha BLOCKS the enclosure flood below,
    so a faint-but-real contour stroke (dist > `lo`) SEALS the silhouette
    and enclosed interiors survive. Wave 5.4's binary experiments proved
    both failure modes: lo=22 leaked faint contour and the flood ate
    head/neck and pale feather rows (owner-reported 2026-10-06); lo=10
    painted the whole study image opaque (hard card, PNG border visible).
    The graded ramp is the right regime. -> CLOSE ENCLOSED HOLES -> grow
    (catch soft edges) -> feather. Returns the RGBA crop at the silhouette
    bounding box. Raises if no subject distinguishes itself from the
    ground."""
    rgb = img.convert("RGB")
    paper = bg_color(rgb)
    solid = Image.new("RGB", rgb.size, paper)
    dc = [ImageChops.difference(rgb.split()[i], solid.split()[i])
          for i in range(3)]
    dist = ImageChops.lighter(ImageChops.lighter(dc[0], dc[1]), dc[2])
    span = max(1, hi - lo)
    a = dist.point(lambda v: 0 if v <= lo
                   else (255 if v >= hi else (v - lo) * 255 // span))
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


def tight_crop(img: Image.Image, thresh: int = 96, max_thresh: int = 224,
               detach: int = 8, pad: int = 8) -> Image.Image:
    """SHRINK-WRAP an RGBA to its content (owner 2026-10-06: "shrink-wrap
    / auto-crop those images before we apply them"). Re-crops to the
    bounding box of definite alpha, plus `pad`, so low-alpha haze, paper-
    texture speckle and EMPTY MARGIN stop inflating the contain-fit — the
    subject applies as large as the zone allows, centred on real ink.
    Model-generated studies carry frame vignette whose shadow can reach
    high alpha at the image BORDER (measured: up to ~200 on the t12
    assets), so a single threshold would let the frame win the box. The
    threshold therefore ESCALATES (thresh, +32, ... max_thresh) until the
    bounding box DETACHES from every image border by `detach`; if it never
    does (a subject legitimately running to the edge), the box at
    max_thresh is used — conservative, never frame-inclusive. Alpha is
    untouched: only the crop window changes. Deterministic; returns the
    image unchanged when no definite content exists."""
    a = img.split()[3]
    W, H = img.size
    box = None
    for T in range(thresh, max_thresh + 1, 32):
        m = a.point(lambda v, T=T: 255 if v >= T else 0)
        box = m.getbbox()
        if not box:
            return img
        x0, y0, x1, y1 = box
        if (x0 >= detach and y0 >= detach and
                x1 <= W - detach and y1 <= H - detach):
            break
    x0, y0, x1, y1 = box
    cb = (max(0, x0 - pad), max(0, y0 - pad),
          min(W, x1 + pad), min(H, y1 + pad))
    return img.crop(cb)


def paste_study(img: Image.Image, box, path, paper: tuple[int, int, int]) -> None:
    """Contain-fit a SILHOUETTE-CUT 'study' centered in its zone box.
    First the study's own paper is white-balanced onto the plate's exact
    page colour (match_paper), so any paper visible through the feathered
    silhouette fringe or enclosed light pockets is the page itself. Then
    it is cut by its ink silhouette from its (matched) ground;
    forward-compatible: a pre-existing non-opaque alpha (e.g. a production
    transparent-ground regen) is honored as-is, with the same recolour.
    Finally SHRINK-WRAP (tight_crop): the content bounding box — not image
    margins or alpha haze — governs the contain-fit, so the subject fills
    the zone. Deterministic."""
    x0, y0, x1, y1 = (int(round(v)) for v in box)
    # LOCAL substrate target (wave 5.5, owner 2026-10-07: "the studies
    # have an odd color cast"): the plate substrate is the hero PAPER and
    # it is NON-uniform (soft vignette). White-balancing to the GLOBAL
    # ring-cluster colour left each study's ground lighter/cooler than the
    # page directly beneath it. Sample the bright paper cluster WITHIN the
    # destination box instead, so the study's ground equals the exact
    # local substrate it lands on. (Bright-cluster logic already tolerates
    # hero ink intruding into the box; `paper` remains the fallback.)
    try:
        dst_bg = bg_color(img.crop((x0, y0, x1, y1)))
    except Exception:  # noqa: BLE001 — degenerate box: global fallback
        dst_bg = paper
    st = Image.open(path)
    ext_alpha = None
    if st.mode == "RGBA":
        amean = sum(st.split()[3].getdata()) / (st.width * st.height)
        if amean < 250:
            ext_alpha = st.split()[3]
    st_rgb = st.convert("RGB")
    st_rgb = match_paper(st_rgb, bg_color(st_rgb), dst_bg)
    seg = (Image.merge("RGBA", [*st_rgb.split(), ext_alpha])
           if ext_alpha is not None else segment_silhouette(st_rgb))
    seg = tight_crop(seg)
    bw, bh = x1 - x0, y1 - y0
    s = min(bw / seg.width, bh / seg.height)
    nw, nh = max(1, int(seg.width * s)), max(1, int(seg.height * s))
    seg = seg.resize((nw, nh), Image.LANCZOS)
    img.paste(seg, (x0 + (bw - nw) // 2, y0 + (bh - nh) // 2),
              seg.split()[3])


def study_keepout_mask(canvas_wh, sf, box_paths, extra_boxes=(),
                       dilate: float = 24) -> Image.Image:
    """Hero-generation keep-out mask (wave-6.3, 2026-10-08; owner):
    white = changeable, BLACK = untouched, at `sf`x plate scale (the
    mask is 1:1 with the canvas it accompanies). Blacks the
    studies' ACTUAL silhouette footprints - the SAME
    segment/tight-crop/contain placement paste_study applies (mask
    and paste can never disagree about where a study lands), dilated
    by `dilate` plate-px for the feathered edge and model-slop
    headroom - instead of the bounding boxes, imposing strictly LESS
    on the hero's allowed space. `extra_boxes` (plate coords) are
    blacked as rectangles (the title band has no silhouette)."""
    cw, ch = int(round(canvas_wh[0])), int(round(canvas_wh[1]))
    m = Image.new("L", (cw, ch), 255)
    d = ImageDraw.Draw(m)
    for (x0, y0, x1, y1) in extra_boxes:
        d.rectangle([int(x0 * sf), int(y0 * sf), int(x1 * sf),
                     int(y1 * sf)], fill=0)
    ker = 2 * max(1, int(round(dilate * sf))) + 1
    for box, path in box_paths:
        st = Image.open(path).convert("RGB")
        seg = tight_crop(segment_silhouette(st))
        bw, bh = (box[2] - box[0]) * sf, (box[3] - box[1]) * sf
        s = min(bw / seg.width, bh / seg.height)
        nw, nh = max(1, int(seg.width * s)), max(1, int(seg.height * s))
        seg = seg.resize((nw, nh), Image.LANCZOS)
        ox = int(round(box[0] * sf)) + (int(round(bw)) - nw) // 2
        oy = int(round(box[1] * sf)) + (int(round(bh)) - nh) // 2
        sil = seg.split()[3].point(lambda v: 255 if v > 8 else 0)
        sil = sil.filter(ImageFilter.MaxFilter(ker))
        m.paste(0, (ox, oy), sil)
    return m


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
