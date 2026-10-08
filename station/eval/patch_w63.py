#!/usr/bin/env python3
"""Wave-6.3 patch (asserted, one process): geometry + silhouette keep-out
+ interpolation fix. Applied atomically; aborts before writing if ANY
anchor mismatches."""
from __future__ import annotations

from pathlib import Path

HERE = Path(__file__).resolve().parent
CONST = HERE / "plate" / "constants.py"
IMAGING = HERE / "plate" / "imaging.py"
PILOT = HERE / "run_wave6_pilot.py"

EDITS: list[tuple[Path, str, str]] = [
    # 1. constants: wing stretch + head slide (stops short of STAMP_ZONE)
    (CONST,
     "WING_BOX = (0.026 * W, 0.780 * H, 0.342 * W, 0.984 * H)\n"
     "HEAD_BOX = (0.356 * W, 0.780 * H, 0.672 * W, 0.984 * H)",
     "# wave-6.3 (2026-10-08, owner): the wing study is LANDSCAPE (fan\n"
     "# ~2.06:1) - the near-square box left it floating at 56% coverage.\n"
     "# Stretch the wing box toward the subject's shape; the head slides\n"
     "# over (owner: \"that is fine\"), stopping short of the stamp grid\n"
     "# (STAMP_ZONE starts 0.835W). Both studies then fill ~91% of their\n"
     "# boxes; the head trades ~16% linear size for the wing gaining 1.6x.\n"
     "WING_BOX = (0.026 * W, 0.780 * H, 0.540 * W, 0.984 * H)\n"
     "HEAD_BOX = (0.557 * W, 0.780 * H, 0.821 * W, 0.984 * H)"),

    # 2. imaging: silhouette keep-out mask helper (parity with paste_study)
    (IMAGING,
     "    img.paste(seg, (x0 + (bw - nw) // 2, y0 + (bh - nh) // 2),\n"
     "              seg.split()[3])\n",
     "    img.paste(seg, (x0 + (bw - nw) // 2, y0 + (bh - nh) // 2),\n"
     "              seg.split()[3])\n\n\n"
     "def study_keepout_mask(canvas_wh, sf, box_paths, extra_boxes=(),\n"
     "                       dilate: float = 24) -> Image.Image:\n"
     "    \"\"\"Hero-generation keep-out mask (wave-6.3, 2026-10-08; owner):\n"
     "    white = changeable, BLACK = untouched, at `sf`x plate scale (the\n"
     "    mask is 1:1 with the canvas it accompanies). Blacks the\n"
     "    studies' ACTUAL silhouette footprints - the SAME\n"
     "    segment/tight-crop/contain placement paste_study applies (mask\n"
     "    and paste can never disagree about where a study lands), dilated\n"
     "    by `dilate` plate-px for the feathered edge and model-slop\n"
     "    headroom - instead of the bounding boxes, imposing strictly LESS\n"
     "    on the hero's allowed space. `extra_boxes` (plate coords) are\n"
     "    blacked as rectangles (the title band has no silhouette).\"\"\"\n"
     "    cw, ch = int(round(canvas_wh[0])), int(round(canvas_wh[1]))\n"
     "    m = Image.new(\"L\", (cw, ch), 255)\n"
     "    d = ImageDraw.Draw(m)\n"
     "    for (x0, y0, x1, y1) in extra_boxes:\n"
     "        d.rectangle([int(x0 * sf), int(y0 * sf), int(x1 * sf),\n"
     "                     int(y1 * sf)], fill=0)\n"
     "    ker = 2 * max(1, int(round(dilate * sf))) + 1\n"
     "    for box, path in box_paths:\n"
     "        st = Image.open(path).convert(\"RGB\")\n"
     "        seg = tight_crop(segment_silhouette(st))\n"
     "        bw, bh = (box[2] - box[0]) * sf, (box[3] - box[1]) * sf\n"
     "        s = min(bw / seg.width, bh / seg.height)\n"
     "        nw, nh = max(1, int(seg.width * s)), max(1, int(seg.height * s))\n"
     "        seg = seg.resize((nw, nh), Image.LANCZOS)\n"
     "        ox = int(round(box[0] * sf)) + (int(round(bw)) - nw) // 2\n"
     "        oy = int(round(box[1] * sf)) + (int(round(bh)) - nh) // 2\n"
     "        sil = seg.split()[3].point(lambda v: 255 if v > 8 else 0)\n"
     "        sil = sil.filter(ImageFilter.MaxFilter(ker))\n"
     "        m.paste(0, (ox, oy), sil)\n"
     "    return m\n"),

    # 3. pilot: import the helper
    (PILOT,
     "from plate.imaging import paint_stamps, paste_study  # noqa: E402",
     "from plate.imaging import (paint_stamps, paste_study,  # noqa: E402\n"
     "                           study_keepout_mask)"),

    # 4. pilot: data-URL encoder extracted (shared by rect + silhouette)
    (PILOT,
     "def keep_out_mask_data_url(Wd: int, Hd: int, boxes) -> str:\n"
     "    \"\"\"Hard keep-out mask for the updated adapter: white = change,\n"
     "    BLACK = untouched, one PNG encoded as a data URL (the adapter does\n"
     "    not fetch http URLs — its own 400 says so). Native canvas size, so\n"
     "    mask and canvas stay 1:1 (send the canvas full-size, not\n"
     "    b64_downscaled, when using it).\"\"\"\n"
     "    m = Image.new(\"L\", (Wd, Hd), 255)\n"
     "    dr = ImageDraw.Draw(m)\n"
     "    for (x0, y0, x1, y1) in boxes:\n"
     "        dr.rectangle([int(x0), int(y0), int(x1), int(y1)], fill=0)\n"
     "    buf = io.BytesIO()\n"
     "    m.save(buf, \"PNG\")\n"
     "    return (\"data:image/png;base64,\"\n"
     "            + base64.b64encode(buf.getvalue()).decode())",
     "def mask_data_url(m: Image.Image) -> str:\n"
     "    \"\"\"Encode a full-canvas L mask as the data URL the updated\n"
     "    adapter demands (it does not fetch http URLs — its own 400\n"
     "    says so). The mask must be 1:1 with the canvas it accompanies.\"\"\"\n"
     "    buf = io.BytesIO()\n"
     "    m.save(buf, \"PNG\")\n"
     "    return \"data:image/png;base64,\" + base64.b64encode(\n"
     "        buf.getvalue()).decode()\n\n\n"
     "def keep_out_mask_data_url(Wd: int, Hd: int, boxes) -> str:\n"
     "    \"\"\"Rectangle keep-out mask (white = change, BLACK =\n"
     "    untouched), 1:1 with the canvas.\"\"\"\n"
     "    m = Image.new(\"L\", (Wd, Hd), 255)\n"
     "    dr = ImageDraw.Draw(m)\n"
     "    for (x0, y0, x1, y1) in boxes:\n"
     "        dr.rectangle([int(x0), int(y0), int(x1), int(y1)], fill=0)\n"
     "    return mask_data_url(m)"),


    # 6. pilot: cut-on-native + single LANCZOS (interpolation fix)
    (PILOT,
     "    hr = Image.open(io.BytesIO(hr_png)).convert(\"RGB\")\n"
     "    if hr.size != (W, H):\n"
     "        hr = hr.resize((W, H))\n"
     "\n"
     "    # E: deterministic assembly ------------------------------------------\n"
     "    lo_floor = max(12, substrate_noise_lo(S) + 4)\n"
     "    print(f\"hero cutout lo floor = {lo_floor} \"\n"
     "          f\"(master-S mottle p99 anchored)\", flush=True)\n"
     "    base = S.copy()\n"
     "    fig = cutout_figure(hr, lo=lo_floor, hi=max(44, lo_floor + 32))",
     "    hr = Image.open(io.BytesIO(hr_png)).convert(\"RGB\")\n"
     "    print(f\"hero raster as received: {hr.size} (adapter bucket; \"\n"
     "          f\"plate {W}x{H})\", flush=True)\n"
     "\n"
     "    # E: deterministic assembly ------------------------------------------\n"
     "    lo_floor = max(12, substrate_noise_lo(S) + 4)\n"
     "    print(f\"hero cutout lo floor = {lo_floor} \"\n"
     "          f\"(master-S mottle p99 anchored)\", flush=True)\n"
     "    base = S.copy()\n"
     "    # wave-6.3: cut on the RECEIVED raster (ramp thresholds are\n"
     "    # scale-invariant luma distances; grow/feather track the scale so\n"
     "    # the PLATE-scale edge behaviour is unchanged), then ONE LANCZOS\n"
     "    # resize of the RGBA. Old chain: default bicubic RGB upscale first,\n"
     "    # cut after - double interpolation amplifying the model's block\n"
     "    # noise (the \"hash\" at 100% zoom). The raster itself is the next\n"
     "    # step: the adapter buckets ~1.06MP by aspect only (probe_bucket\n"
     "    # 2026-10-08) - supersampling is an adapter-side change.\n"
     "    k = hr.width / W\n"
     "    fig = cutout_figure(hr, lo=lo_floor, hi=max(44, lo_floor + 32),\n"
     "                        grow=max(1, int(round(5 * k))),\n"
     "                        feather=max(1, int(round(5 * k))))\n"
     "    if fig.size != (W, H):\n"
     "        fig = fig.resize((W, H), Image.LANCZOS)"),
]


# EDIT 5 (marker splice, no transcribed indentation): the hero-roll region
# from the call_stage start through the old mask descriptor line.
SP_SM = '        hr_png = call_stage("edit", p_hero'
SP_EM = 'mask="keep-out 2 boxes",'
SP_NEW = (
    "        # wave-6.3 (owner): keep-out = the studies' ACTUAL silhouette\n"
    "        # footprints (same placement as the paste, feather + dilate\n"
    "        # guard) + the title band - not the bounding boxes: strictly\n"
    "        # less imposed on the hero's allowed space.\n"
    "        mk = study_keepout_mask(\n"
    "            (W, H), 1.0,\n"
    "            [(WING_BOX, ART / \"pilot-wing.png\"),\n"
    "             (HEAD_BOX, ART / \"pilot-head-female.png\")],\n"
    "            extra_boxes=[TITLE_MASK_BOX], dilate=24)\n"
    "        hr_png = call_stage(\"edit\", p_hero, f\"{W}x{H}\",\n"
    "                            [b64_jpeg(her, H),\n"
    "                             _ref_b64(\"wiki-downy-male-a.jpg\"),\n"
    "                             _ref_b64(\"aab-hero-stump.jpg\")],\n"
    "                            extra_fields={\"mask_url\": mask_data_url(mk)},\n"
    "                            omit_size=True)\n"
    "        if hr_png is None:\n"
    "            raise SystemExit(\"hero edit failed\")\n"
    "        hr_path.write_bytes(hr_png)\n"
    "        log_entry(stage=\"hero\",\n"
    "                  kind=\"edit(clean-S+silhouette-keepout+2refs)\",\n"
    "                  size=\"native(1760x2368)\",\n"
    "                  mask=\"sil(2 studies)+title band\",\n")


def main() -> None:
    texts = {p: p.read_text() for p, _, _ in EDITS}
    for i, (path, old, new) in enumerate(EDITS, 1):
        n = texts[path].count(old)
        if n != 1:
            raise SystemExit(f"EDIT {i} ({path.name}): anchor found {n}x, "
                             f"aborting (file untouched)")
        texts[path] = texts[path].replace(old, new)
    # EDIT 5: marker splice (verified unique)
    t = texts[PILOT]
    if t.count(SP_SM) != 1 or t.count(SP_EM) != 1:
        raise SystemExit(f"EDIT 5 splice markers: "
                         f"{t.count(SP_SM)}x/{t.count(SP_EM)}x, aborting")
    si = t.index(SP_SM)
    ei = t.index(SP_EM, si) + len(SP_EM)
    texts[PILOT] = t[:si] + SP_NEW + t[ei:]
    for path, txt in texts.items():
        path.write_text(txt)
        print(f"wrote {path.name}")
    print(f"ALL {len(EDITS) + 1} EDITS APPLIED")


if __name__ == "__main__":
    main()
