"""Species-general plate artwork: brief, detail studies and hero figure.

Generalises run_wave6_pilot.py (Downy-only prompts, hand-picked photos). No
species content lives here (D-024): a vision call reads the reference photos
and the validated profile and returns an ART BRIEF - where the right bird and
its head are in each photo, how the bird should stand, and what its head and
wing look like. Everything lettered is composed later, so every prompt forbids
text.

Order: brief -> head study -> wing study -> hero (masked away from the studies
and the title band) -> assemble().
"""
from __future__ import annotations

import io
import json
from collections.abc import Callable
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

from .chrome import stamp_grid_plan
from .compose import vector_pass
from .constants import H, HEAD_BOX, W, WING_BOX
from .imaging import (_fill_holes, match_paper, paint_stamps, study_keepout_mask,
                      tight_crop)
from .vision_layout import SCALE_RECT

SUBSTRATE = Path(__file__).resolve().parent / "assets" / "paper.png"
WHITE = (251, 248, 241)  # white plumage on the cream sheet
TITLE_MASK_BOX = (400.0, 0.0, 1360.0, 300.0)

# chat(prompt, [jpeg bytes], schema name, schema) -> parsed JSON
Chat = Callable[[str, list[bytes], str, dict], dict]
# paint(prompt, [image bytes], size or None, mask png or None) -> image bytes
Paint = Callable[[str, list[bytes], str | None, bytes | None], bytes]

_BOX = {"type": "array", "items": {"type": "integer"}, "minItems": 4, "maxItems": 4}
BRIEF_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["photos", "pose", "support", "head", "wing", "colours"],
    "properties": {
        "photos": {"type": "array", "items": {
            "type": "object",
            "additionalProperties": False,
            "required": ["photo", "adult_of_species", "bird_box", "head_box",
                         "body_score", "head_score"],
            "properties": {
                "photo": {"type": "integer"},
                "adult_of_species": {"type": "boolean"},
                "bird_box": _BOX,
                "head_box": _BOX,
                "body_score": {"type": "integer", "minimum": 0, "maximum": 5},
                "head_score": {"type": "integer", "minimum": 0, "maximum": 5},
            }}},
        "pose": {"type": "string"},
        "support": {"type": "string"},
        "head": {"type": "string"},
        "wing": {"type": "string"},
        "colours": {"type": "array", "items": {
            "type": "object",
            "additionalProperties": False,
            "required": ["name", "hex"],
            "properties": {"name": {"type": "string"},
                           "hex": {"type": "string", "pattern": "^#[0-9a-fA-F]{6}$"}}}},
    },
}

NO_TEXT = ("ABSOLUTELY NO text, letters, digits, labels, arrows, rulers, "
           "borders or frames anywhere in the image. ")
FLAT_GROUND = (
    "BACKGROUND CONTRACT: the background is a perfectly flat, matte, uniform "
    "SOLID COLOUR - warm paper cream, the single tone #FAF7F0 - covering the "
    "ENTIRE canvas identically. NO paper grain, NO texture, NO vignette, NO "
    "shadows. The drawing is CENTRED, with a wide empty margin on all four "
    "sides; it never touches or runs off a canvas edge. ")
STYLE = ("Fine graphite and confident ink linework with restrained, transparent "
         "watercolour washes, like a careful naturalist's field notebook; not "
         "engraving, not photorealistic. ")


def brief_prompt(profile: dict, count: int) -> str:
    return f"""You are the art director for a naturalist's field-journal plate of one bird species.

Species: {profile["common_name"]} ({profile["scientific_name"]}), family {profile["family"]}
Behavior: {profile["behavior"]}
Field marks:
{chr(10).join("- " + m for m in profile["field_marks"])}
Palette: {", ".join(profile["palette"])}

You see {count} reference photographs, numbered 1 to {count} in order.

photos: one entry per photograph. Other species may be present: use only the {profile["common_name"]}.
- adult_of_species: true only if a clear adult of this species is visible.
- bird_box: [x0, y0, x1, y1] around that one bird, in thousandths of the image width and height (0-1000). [0,0,0,0] if absent.
- head_box: the same for its head only, including the whole bill. [0,0,0,0] if not visible.
- body_score: 0-5, how well the whole body and its proportions can be studied (side view, sharp, unobstructed).
- head_score: 0-5, the same for a side view of the head and bill.

pose: one sentence. A calm, typical, side-on resting posture for this species with every limb it would really show, as an illustrator would paint it. Do not mention scenery.
support: a short noun phrase for the smallest natural thing this species typically stands, perches or floats on (for example a bare twig, a patch of mud, a little calm water).
head: two or three sentences describing exactly what the side view of an adult's head looks like: bill shape, length relative to the head, and colour; eye colour; crown, face and throat pattern. State only what the photographs show or you are certain of; where a field mark contradicts the photographs, follow the photographs.
wing: two or three sentences describing the UPPER side of one spread adult wing: base colour, wing bars or their absence, and the colour of the coverts, secondaries and primaries. If the wing is plain, say so.
colours: the 3 to 6 main plumage and bare-part colours, most extensive first, each with a plain name of at most three words and a hex value matching the real bird.
"""


def make_brief(profile: dict, photos: list[bytes], chat: Chat) -> dict:
    brief = chat(brief_prompt(profile, len(photos)), photos, "art_brief", BRIEF_SCHEMA)
    if not 1 <= len(brief["colours"]) <= 6:
        raise ValueError(f"art brief has {len(brief['colours'])} colours, need 1-6")
    return brief


def _jpeg(img: Image.Image, side: int) -> bytes:
    img = img.convert("RGB")
    img.thumbnail((side, side), Image.LANCZOS)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=93)
    return out.getvalue()


def photo_bytes(path: Path, side: int = 1280) -> bytes:
    return _jpeg(ImageOps.exif_transpose(Image.open(path)), side)


def _crop(photo: bytes, box: list[int], pad: float) -> Image.Image | None:
    img = Image.open(io.BytesIO(photo)).convert("RGB")
    x0, x1 = sorted((box[0], box[2]))
    y0, y1 = sorted((box[1], box[3]))
    if x1 - x0 < 10 or y1 - y0 < 10:
        return None
    px, py = (x1 - x0) * pad, (y1 - y0) * pad
    return img.crop((int(max(0, x0 - px) / 1000 * img.width),
                     int(max(0, y0 - py) / 1000 * img.height),
                     int(min(1000, x1 + px) / 1000 * img.width),
                     int(min(1000, y1 + py) / 1000 * img.height)))


def pick(brief: dict, photos: list[bytes], kind: str, count: int,
         min_side: int, pad: float) -> list[bytes]:
    """Best crops of the right bird, best score first."""
    ranked = sorted((p for p in brief["photos"]
                     if p["adult_of_species"] and p[f"{kind}_score"] >= 3
                     and 1 <= p["photo"] <= len(photos)),
                    key=lambda p: -p[f"{kind}_score"])
    out: list[bytes] = []
    for p in ranked:
        crop = _crop(photos[p["photo"] - 1],
                     p["bird_box" if kind == "body" else "head_box"], pad)
        if crop is None or max(crop.size) < min_side:
            continue
        if max(crop.size) < 768:
            k = 768 / max(crop.size)
            crop = crop.resize((int(crop.width * k), int(crop.height * k)), Image.LANCZOS)
        if kind == "head":
            side = int(max(crop.size) * 1.5)
            card = Image.new("RGB", (side, side), (250, 247, 240))
            card.paste(crop, ((side - crop.width) // 2, (side - crop.height) // 2))
            crop = card
        out.append(_jpeg(crop, 1280))
        if len(out) == count:
            break
    return out


def head_prompt(profile: dict, brief: dict, has_photo: bool) -> str:
    photo = ("The accompanying photograph shows a real bird of this species: match "
             "its bill, eye and face pattern faithfully, but do NOT copy its "
             "background, crop or lighting. " if has_photo else "")
    return (f"Make a CLOSE-UP STUDY OF ONE BIRD'S HEAD ONLY: an adult "
            f"{profile['common_name']} ({profile['scientific_name']}) in profile, "
            "facing left. The neck fades out softly just below the head. NO body, NO "
            "wings, NO feet, NO perch, NO branch, NO water, NO second bird. "
            + photo + brief["head"] + " Exactly one bill, closed. " + STYLE
            + NO_TEXT + FLAT_GROUND)


def wing_prompt(profile: dict, brief: dict) -> str:
    return (f"Paint a study of ONE SPREAD BIRD WING BY ITSELF: a single detached "
            f"wing of an adult {profile['common_name']} ({profile['scientific_name']}), "
            "upper side, slightly fanned, lying flat, with the leading edge at the top "
            "and the feather tips pointing down and to the right. NO bird body, NO "
            "head, NO tail, NO legs, NO other creature. "
            + brief["wing"] + " " + STYLE + NO_TEXT + FLAT_GROUND)


def hero_prompt(profile: dict, brief: dict, photos: int) -> str:
    refs = ("The other images are photographs of real birds of this species. "
            "Synthesize their anatomy, proportions, plumage and colours; do NOT copy "
            "their background, crop or lighting. " if photos else "")
    marks = "\n".join(f"- {m}" for m in profile["field_marks"])
    return (f"Paint ONE complete adult {profile['common_name']} "
            f"({profile['scientific_name']}) directly on the sheet of paper shown in "
            "the first image. Keep that paper's exact tone, texture and vignette "
            f"unchanged everywhere. {refs}\n"
            f"Posture: {brief['pose']}\n"
            f"Support: {brief['support']}, kept small and simple; no other scenery.\n"
            f"Head: {brief['head']}\n"
            f"Facts that govern the figure (never write them):\n{marks}\n"
            "The whole bird is visible from bill to tail, large and slightly right of "
            "centre, with quiet empty paper around it. One head, one bill, one tail, "
            "and only the wings and legs a real bird would show in this posture. A standing "
            "bird shows both legs and both feet, the far leg a little behind the near one. "
            + STYLE + NO_TEXT + "No shadows on the paper, no second bird.")


def _png(img: Image.Image) -> bytes:
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


def touches_edge(img: Image.Image, limit: float = 0.02) -> bool:
    """True if ink covers more than `limit` of any one border strip."""
    ink = _distance(img.convert("RGB")).point(lambda v: 255 if v > 40 else 0)
    w, h = ink.size
    strips = ((0, 0, w, 6), (0, h - 6, w, h), (0, 0, 6, h), (w - 6, 0, w, h))
    return any(ink.crop(b).histogram()[255] > limit * (b[2] - b[0]) * (b[3] - b[1])
               for b in strips)


def paint_all(profile: dict, brief: dict, photos: list[bytes], paint: Paint,
              out: Path, corrections: tuple[str, ...] = ()) -> None:
    """Write head.png, wing.png and hero.png; existing files are kept.
    corrections are a reviewer's findings about an earlier attempt."""
    out.mkdir(parents=True, exist_ok=True)
    faults = ("\nAn earlier version was rejected. Avoid these faults where they concern this "
              "picture:\n" + "\n".join(f"- {c}" for c in corrections)) if corrections else ""

    def stage(name: str, prompt: str, images: list[bytes], size: str | None,
              mask: bytes | None = None) -> None:
        path = out / f"{name}.png"
        if path.exists():
            return
        prompt += faults
        (out / f"{name}.prompt.txt").write_text(prompt)
        for _ in range(3):
            img = Image.open(io.BytesIO(paint(prompt, images, size, mask))).convert("RGB")
            if name == "hero" or not touches_edge(img):
                break
        else:
            raise ValueError(f"{name} study kept running off the canvas")
        img.save(path)

    sheet = Image.open(SUBSTRATE).convert("RGB")
    flat = _png(Image.new("RGB", (1200, 900), (250, 247, 240)))
    heads = pick(brief, photos, "head", 1, 120, 0.12)
    stage("head", head_prompt(profile, brief, bool(heads)),
          heads or [_png(Image.new("RGB", (1200, 1200), (250, 247, 240)))], "1200x1200")
    stage("wing", wing_prompt(profile, brief), [flat], "1200x900")
    bodies = pick(brief, photos, "body", 2, 250, 0.06)
    mask = study_keepout_mask((W, H), 1.0, [(WING_BOX, out / "wing.png"),
                                            (HEAD_BOX, out / "head.png")],
                              extra_boxes=[TITLE_MASK_BOX], dilate=24)
    stage("hero", hero_prompt(profile, brief, len(bodies)),
          [_jpeg(sheet, H), *bodies], None, _png(mask))


def find_support(art: Path, chat: Chat) -> None:
    """For a white bird, record where its body meets the water or ground, so that
    only the bird is painted white."""
    path, hero = art / "support.json", Image.open(art / "hero.png").convert("RGB")
    if path.exists() or pale_share(hero) <= 0.4:
        return
    path.write_text(json.dumps(chat(
        "This is a painting of one bird. Give y, from 0 (top edge) to 1000 (bottom edge), of the "
        "lowest point of the bird itself: the waterline if it floats, otherwise its feet. Give "
        "left and right, from 0 (left edge) to 1000 (right edge), of where the body meets the "
        "water at that line, or of the feet. Leave out reflections, water and ground.", [_jpeg(hero, 1200)], "support",
        {"type": "object", "additionalProperties": False, "required": ["y", "left", "right"],
         "properties": {n: {"type": "integer", "minimum": 0, "maximum": 1000}
                        for n in ("y", "left", "right")}})))


def _distance(rgb: Image.Image) -> Image.Image:
    solid = Image.new("RGB", rgb.size, ground(rgb))
    dc = [ImageChops.difference(a, b) for a, b in zip(rgb.split(), solid.split())]
    return ImageChops.lighter(ImageChops.lighter(dc[0], dc[1]), dc[2])


def ground(img: Image.Image) -> tuple[int, int, int]:
    """The paper colour: median of the outer band. bg_color reads the very edge,
    which a painting often shades darker than the paper around the bird."""
    small = img.convert("RGB").resize((200, 270), Image.BILINEAR)
    band = [small.getpixel((x, y)) for y in range(5, 265) for x in range(5, 195)
            if not (30 <= x < 170 and 40 <= y < 230)]
    return tuple(sorted(c[i] for c in band)[len(band) // 2] for i in range(3))


def drop_haze(alpha: Image.Image, strength: Image.Image) -> Image.Image:
    """Clear the parts of an alpha that hold no real ink: paper shading, not subject.
    Works on connected patches of a 1/8 size copy."""
    w, h = alpha.width // 8, alpha.height // 8
    on = alpha.resize((w, h), Image.BOX).load()
    ink = strength.point(lambda v: 255 if v > 60 else 0).resize((w, h), Image.BOX).load()
    todo = {(x, y) for y in range(h) for x in range(w) if on[x, y] > 2}
    patches = []
    while todo:
        stack, patch = [todo.pop()], []
        while stack:
            x, y = stack.pop()
            patch.append((x, y))
            for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if q in todo:
                    todo.remove(q)
                    stack.append(q)
        patches.append((sum(ink[q] for q in patch), patch))
    most = max((total for total, _ in patches), default=0)
    keep = Image.new("L", (w, h), 0)
    for total, patch in patches:
        if total and total >= 0.02 * most:
            for q in patch:
                keep.putpixel(q, 255)
    keep = keep.filter(ImageFilter.MaxFilter(3)).resize(alpha.size, Image.BILINEAR)
    return ImageChops.multiply(alpha, keep)


def outline_shape(img: Image.Image, strength: Image.Image, close_bottom: bool) -> Image.Image:
    """The subject's shape from its drawn lines. Finds white plumage, which has
    the paper's own colour. close_bottom joins the open neck of a head study."""
    k = img.width / W
    grey = img.convert("L")
    lines = ImageChops.difference(grey, grey.filter(ImageFilter.GaussianBlur(9 * k)))
    lines = lines.point(lambda v: 255 if v > 4 else 0).filter(ImageFilter.MedianFilter(3))
    w, h = img.width // 4, img.height // 4
    n = max(3, round(7 * k) | 1)
    small = lines.resize((w, h), Image.BOX).point(lambda v: 255 if v > 20 else 0)
    small = small.filter(ImageFilter.MaxFilter(n))
    if close_bottom:
        solid = drop_haze(small.resize(img.size), strength).resize((w, h), Image.BOX)
        box = solid.point(lambda v: 255 if v > 128 else 0).getbbox()
        if box:
            y = box[3] - max(2, (box[3] - box[1]) // 12)
            row = [x for x in range(w) if solid.getpixel((x, y)) > 128]
            if row:
                ImageDraw.Draw(small).line((row[0], y, row[-1], y), fill=255, width=2)
    # shrink by the growth above plus the reach of the blur, back to the drawn line
    shape = _fill_holes(small).filter(ImageFilter.MinFilter(n))
    shape = shape.filter(ImageFilter.MinFilter(max(3, round(4 * k) | 1)))
    shape = shape.resize(img.size, Image.BILINEAR)
    return drop_haze(shape, strength)


def pale_share(img: Image.Image) -> float:
    """How much of the subject has the paper's colour: about 0.1 for a dark bird,
    over 0.6 for a white one."""
    strength = _distance(img)
    shape = outline_shape(img, strength, False)
    ink = _fill_holes(strength.point(lambda v: 255 if v > 28 else 0))
    missed = sum(ImageChops.subtract(shape, ink).histogram()[128:])
    return missed / max(1, sum(shape.histogram()[128:]))


def cutout(img: Image.Image, sheet: Image.Image, *, study: str = "",
           support: dict | None = None) -> Image.Image:
    """Alpha cut-out of a painting, its paper matched to the sheet it goes on.
    A white bird keeps white plumage, but not the support (find_support) under it."""
    original, pale = img, pale_share(img) > 0.4
    img = match_paper(img, ground(img), ground(sheet))
    hist, total, seen, noise = _distance(sheet).histogram(), sheet.width * sheet.height, 0, 255
    for v in range(256):
        seen += hist[v]
        if seen >= 0.99 * total:
            noise = v
            break
    lo = max(12, noise + 4)
    hi = max(44, lo + 32)
    strength = _distance(img)
    a = strength.point(
        lambda v: 0 if v <= lo else 255 if v >= hi else (v - lo) * 255 // (hi - lo))
    r = max(1, round(5 * img.width / W))
    a = _fill_holes(drop_haze(a, strength)).filter(ImageFilter.MaxFilter(max(3, r | 1)))
    a = a.filter(ImageFilter.GaussianBlur(r))
    if pale:
        shape = outline_shape(original, strength, study == "head")
        box = shape.getbbox()
        if support:
            y, left, right = (support[n] / 1000 * side for n, side in
                              (("y", img.height), ("left", img.width), ("right", img.width)))
            # nothing below the bird, and beside its base only what flares up and out
            rise, run = 0.06 * img.height, 0.09 * img.height
            keep = Image.new("L", img.size, 0)
            ImageDraw.Draw(keep).polygon(
                [(0, 0), (img.width, 0), (img.width, y - rise), (right + run, y - rise),
                 (right, y), (left, y), (left - run, y - rise), (0, y - rise)], fill=255)
            shape = ImageChops.multiply(shape, keep)
        elif study == "head" and box:  # the neck fades out instead of ending in a line
            top = box[3] - (box[3] - box[1]) // 5
            fade = Image.new("L", (1, img.height), 255)
            for y in range(top, img.height):
                fade.putpixel((0, y), max(0, 255 - 255 * (y - top) // (box[3] - top)))
            shape = ImageChops.multiply(shape, fade.resize(img.size))
        shape = shape.filter(ImageFilter.GaussianBlur(max(1, r / 2)))
        img = Image.composite(match_paper(original, ground(original), WHITE), img, shape)
        a = ImageChops.lighter(a, shape)
    return Image.merge("RGBA", [*img.split(), a])


def clear_of_scale(fig: Image.Image) -> Image.Image:
    """Slide a plate-size figure left, or shrink it, so that it stays off the scale."""
    box = fig.split()[3].point(lambda v: 255 if v > 32 else 0).getbbox()
    limit, margin = round(SCALE_RECT[0]) - 12, round(0.02 * W)
    if not box or box[2] <= limit:
        fig.paste((0, 0, 0, 0), (limit, 0, W, H))  # only haze can be there
        return fig
    subject = fig.crop((0, box[1], W, box[3]))
    s = min(1.0, (limit - margin) / (box[2] - box[0]))
    if s < 1:
        subject = subject.resize((round(W * s), round(subject.height * s)), Image.LANCZOS)
    out = Image.new("RGBA", fig.size, (0, 0, 0, 0))
    out.paste(subject, (limit - round(box[2] * s), box[3] - subject.height))
    out.paste((0, 0, 0, 0), (limit, 0, W, H))
    return out


def place_study(base: Image.Image, box, path: Path, sheet: Image.Image) -> None:
    """Fit a wing or head study, cut from its paper, into its box."""
    x0, y0, x1, y1 = (round(v) for v in box)
    study = tight_crop(cutout(Image.open(path).convert("RGB"), sheet, study=path.stem))
    s = min((x1 - x0) / study.width, (y1 - y0) / study.height)
    study = study.resize((int(study.width * s), int(study.height * s)), Image.LANCZOS)
    base.paste(study, ((x0 + x1 - study.width) // 2, (y0 + y1 - study.height) // 2), study)


def assemble(profile: dict, species, brief: dict, art: Path, layout: str = "vision",
             report: dict | None = None) -> tuple[Image.Image, list[dict]]:
    sheet = Image.open(SUBSTRATE).convert("RGB")
    base = sheet.copy()
    foot = art / "support.json"
    fig = cutout(Image.open(art / "hero.png").convert("RGB"), sheet,
                 support=json.loads(foot.read_text()) if foot.exists() else None)
    if fig.size != (W, H):
        fig = fig.resize((W, H), Image.LANCZOS)
    fig = clear_of_scale(fig)
    base.paste(fig, (0, 0), fig.split()[3])
    place_study(base, WING_BOX, art / "wing.png", sheet)
    place_study(base, HEAD_BOX, art / "head.png", sheet)
    plan = stamp_grid_plan({"palette": [c["name"] for c in brief["colours"]]})
    for chip, colour in zip(plan, brief["colours"]):
        chip["rgb"] = tuple(int(colour["hex"][i:i + 2], 16) for i in (1, 3, 5))
    paint_stamps(base, plan)
    changes = vector_pass(ImageDraw.Draw(base), base, profile, species, "caveat",
                          flow=True, hero_alpha=fig.split()[3], backing=True,
                          paper=ground(sheet), report=report if report is not None else {},
                          layout_mode=layout)
    return base, changes
