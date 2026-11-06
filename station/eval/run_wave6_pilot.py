#!/usr/bin/env python3
"""Wave-6 PILOT (owner-approved architecture, 2026-10-07): the substrate
owns the plate.

Pipeline:
  S  master substrate = artifacts/exp-S.png (REUSED from the substrate
     experiment — verified blank, verified editable; journaled).
  B  female head study — EDIT, reference-conditioned on the
     owner-supplied female photograph (DEVELOPMENT CLASS — no license
     record; replaced with a provenanced asset before integration
     tests), proven flat contract for a clean cutout. The gen-only
     control arm FAILED the species-defining bill twice (att1, att2)
     — prompt space cannot carry bill length; the photo carries it.
  C  wing study — EDIT: [S-crop, aab-flight, mbo-atym-wing] — exercises
     the paint-on-substrate capability with the owner-approved pattern
     lineage.
  D  hero — EDIT: [S + dashed ghost marks at the +100px study keep-outs,
     wiki-downey-male-a, aab-hero-stump] — owner-approved anatomy
     lineage, male (dimorphism: female head vs male hero).
  E  assembly (deterministic, local): base = S; hero figure cutout
     pasted in place (ramp as the frozen segment_silhouette — graded
     ramp + enclosure hole-fill + grow5 + feather5 — with `lo` floored
     at the MASTER substrate's measured mottle p99+4 so a shout pass
     cannot earn alpha on paper mottling); studies pasted via the
     frozen paste_study into their grammar boxes; deterministic UN-DRAW
     of the dash corridor from master S; zone-intrusion audits.

Artwork ONLY — no text layer yet (owner adjudicates the composite first).

Journaled (D-022): prompt-pilot-*.txt + gen-wave6.log JSONL.
Transport mirrors run_phase2_gen._call (8-step gen / 50-step edit,
3x retries, 30s backoff).
"""
from __future__ import annotations

import base64
import io
import json
import sys
import time
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "controller" / "src"))
sys.path.insert(0, str(HERE))
import inky_bird_frame  # noqa: E402,F401

from run_phase2_gen import (_ref_b64, HEAD_BODY, HERO_BODY, WING_BODY)  # noqa: E402
from exp_substrate import b64_jpeg, call, dashed_rect  # noqa: E402
from plate.chrome import stamp_grid_plan  # noqa: E402
from plate.compose import vector_pass  # noqa: E402
from plate.constants import (H, HEAD_BOX, W, WING_BOX)  # noqa: E402
from plate.imaging import _fill_holes, audit_zone_ink, bg_color  # noqa: E402
from plate.imaging import (paint_stamps, paste_study,  # noqa: E402
                           study_keepout_mask)

ART = HERE / "artifacts"
LOG = ART / "gen-wave6.log"
S_PATH = ART / "exp-S.png"
# wave-6.3 keep-out geometry (2026-10-08, owner): the 100px ghost inflation
# is RETIRED for masking — text placement is protected by the alpha-seeded
# river + exact-box occupancy now, so the mask only needs to guard the
# studies' feathered edges (~12px) plus model-slop headroom. A title band
# JOINS the mask so the hero's composition drops below it (owner:
# "artwork too high on the page"). Proven never-masked: the scale area.
MASK_PAD = 24.0
TITLE_MASK_BOX = (400.0, 0.0, 1360.0, 300.0)

W6_SUBSTRATE = (
    "SUBSTRATE CONTRACT: you are painting DIRECTLY ON THE PAPER SHOWN IN "
    "THE FIRST IMAGE - keep its exact tone, texture, fibre mottling and "
    "gentle vignette UNCHANGED everywhere; the painting must look as if "
    "it belonged to this very page from the start. Paint nothing other "
    "than the described subject. Do not add any extra objects, scenery, "
    "shadows, frames or markings. ")

FLAT_CONTRACT = (
    "BACKGROUND CONTRACT: the background is a perfectly flat, matte, "
    "uniform SOLID COLOUR - warm paper cream, the single tone #FAF7F0 - "
    "covering the ENTIRE canvas identically. NO paper grain, NO texture, "
    "NO mottle, NO vignette, NO shadows. The drawing does not touch the "
    "canvas edges. ")

REF_PREFIX = (
    "The FIRST image is the sheet of paper you must paint directly on. "
    "The OTHER images are reference photographs of the real subject - "
    "match its anatomy and pattern faithfully; do NOT copy their "
    "backgrounds, lighting or viewpoints. "
)

# ---------------------------------------------------------------------------
# HERO PROMPT -- PRODUCTION-SHAPE (owner ruling 2026-10-09)
# ---------------------------------------------------------------------------
# Owner: "we must use production-shaped prompts - there is no point in
# inventing our own we do not intend to ship. The masks will enforce
# keepout zones ... let's get RID of the keepout mentions and keep the
# masking."
#
# Built from the vendored plate_prompt() skeleton (prompts.py,
# "field-journal-v6"): identity -> profile field notes -> references in
# attachment order -> reference-role + synthesize clause -> style &
# composition. Clauses ride VERBATIM from production where they apply.
# The only deltas are forced by our plate-only architecture (D-016):
#   * the paper is PROVIDED (Image 1) and must survive - production
#     generates its own page;
#   * no chrome clauses (left-margin text / bottom studies / right ruler)
#     - lettering, scale and studies composite deterministically later;
#   * ZERO keepout prose - the mask (study silhouette footprints + title
#     band) enforces keepouts; prose reserves space twice.
# Deleted vs the ad-hoc pilot string: handwritten anatomy/pose/register
# prose (production delegates to field notes + reference photos), perch
# specification (branch/stump), tail choreography, sex statements
# (references set it). Omitted deliberately: the $imagegen tool marker
# and the final path-copy ops (transport differs: our bridge is an image
# edit on Image 1 with the mask).
#
# ITERATION 2 (roll 1 failure, 2026-10-09): roll 1 typeset the plate's
# text apparatus itself (misspelled genus, decaying scribble down the
# column) exactly where our deterministic lettering flows, and the bird
# came out rotated at an odd angle (owner's reading: the tilt is the
# price paid to reconcile the requested size WITH the grid the field-
# notes dump invited - production dumps the notes BECAUSE it renders
# them and char-verifies; the dump is a layout invitation for us).
# Owner anatomy corrections recorded: the feet are NOT floating
# (underparts feathering reads white) and there is no shearing line -
# the real structural complaint is the rotation. Fix, in production's
# own consequence-register: (a) no-text stake FRONTPLOADED into the
# primary request, (b) field-notes header annotated as accuracy-data-
# only. A generic perch-completeness clause was PROPOSED and REJECTED
# (owner): perching is classification-dependent - waterfowl do not
# perch - species-general means species-general (same doctrine as not
# inheriting production's skimmer clause).
# KNOWN PRODUCTION TEMPLATE DEBT (observed, not inherited): the template
# hardcodes a skimmer-specific mandible clause UNCONDITIONALLY into the
# generic species loop - filed as an upstream observation, not mirrored.
# PHASE-3 PROMOTION DEBT: when the hero stage ships, this builder moves
# INTO the vendored prompts.py so the shipping path uses it verbatim.
def hero_prompt_production_shape(common_name: str, scientific_name: str,
                                 profile: dict) -> str:
    m = profile["measurements"]
    field_marks = "\n".join(f"  - {mark}" for mark in profile["field_marks"])
    palette = ", ".join(profile["palette"])
    return f"""Use case: scientific-educational
Asset type: reusable full-figure specimen illustration for a 13.3-inch color e-paper frame (the plate's lettering, scale, and detail studies are composed in a later deterministic stage)
Primary request: Create the full-figure specimen illustration for the species below, painted directly onto the paper sheet shown in Image 1. The painted image must contain NO lettering, no digits, and no textual elements of any kind: the plate's lettering is composed over this image in a later deterministic stage, and any lettering painted into it will be overwritten and destroy the plate.

Species identity:
- Common name, verbatim: "{common_name}"
- Scientific name, verbatim: "{scientific_name}"
- Family: "{profile["family"]}"

Species-specific field notes (accuracy data only - they govern the painted figure and must never be rendered as text in the image):
- Length: "{m["length"]}"
- Wingspan: "{m["wingspan"]}"
- Weight: "{m["weight"]}"
- Habitat: "{profile["habitat"]}"
- Behavior: "{profile["behavior"]}"
- Field marks:
{field_marks}
- Plumage palette: {palette}

Reference images, in attachment order:
- Image 2: species-accuracy reference photograph (licensed, private collection)
- Image 3: species-accuracy reference photograph (licensed, private collection)

Images 2 onward are licensed species-accuracy references. Synthesize the consistent anatomy, proportions, posture, plumage pattern, and colors across the reference photographs. Do not reproduce any photograph's background, pose, crop, or composition.

Style and composition:
- The page is the provided sheet from Image 1 - warm aged cream naturalist-notebook paper - painted on directly; keep its exact tone, texture, fibre mottling, and gentle vignette unchanged everywhere, so the painting looks as if it had belonged to this very page from the start.
- Fine graphite and confident ink linework with restrained transparent watercolor.
- One full-body bird, large and centered-right, in a natural perched posture.
- The bird remains the dominant page element and confidently uses the available space.
- It should look like a carefully scanned scientific field-journal page, not Audubon, not a decorative poster, not a collage, and not photorealistic.
- Quiet margins. No scenery, map, location, ZIP code, coordinates, date, logo, or watermark.
- Exactly one complete primary bird specimen, with one head, one beak, one anatomically complete pair of wings, one anatomically complete pair of legs, and one tail. In a natural side-on or overlapping pose, the far-side wing or leg may be partly or fully occluded when the visible body geometry clearly supports its natural attachment; do not add a duplicated limb merely to make the count visible. Every visible limb, joint, foot, wing, eye, and tail must remain complete and plausible. Do not depict a second complete bird.
- Render the primary bird's tail as a distinct anatomical structure matching the supplied field mark; do not let folded wing tips obscure or impersonate it.
- When a supplied field mark calls an eye dark and inconspicuous while specifying its pupil shape, keep the iris dark enough to blend into the surrounding plumage while making the pupil readable, and render the supplied pupil shape precisely in every depicted head. When the supplied shape is vertical, use a thin black vertical slit rather than a round or oval pupil. Never invent a vertical slit for a species whose supplied facts specify another shape, and do not substitute a conspicuous amber, gold, or yellow iris ring.
- Render only the described specimen: no lettering, no digits, no rulers, no borders, no frames, no captions, and no added objects, scenery, shadows, or markings of any kind - the plate's lettering and detail studies are composed after this stage.

Generate exactly one image: the completed sheet, painted, covering the entire canvas. Do not merely describe the image.
"""

# --- female head: frozen HEAD_BODY, sex-parameterized, INSET purged ----
HEAD_FEMALE_BODY = HEAD_BODY.replace(
    "Detailed field-guide plate INSET: CLOSE-UP NEAR-PROFILE STUDY of an "
    "adult male Downy Woodpecker",
    "Detailed field-guide study: CLOSE-UP NEAR-PROFILE STUDY of an adult "
    "FEMALE Downy Woodpecker").replace(
    "a small CRIMSON-RED nape patch at the rear of the crown (no red "
    "elsewhere), a large dark rounded eye",
    "a plain black-and-white crown with NO red patch anywhere on the "
    "head (this bird is a FEMALE), a large dark rounded eye").replace(
    "restrained palette (jet black, clean white, muted grey, one small "
    "crimson)",
    "restrained palette (jet black, clean white, muted grey; no crimson "
    "anywhere)")

# --- hero: frozen HERO_BODY, wave-6 layout adaptation (journaled) -------
HERO_W6_BODY = HERO_BODY.replace(
    "adult MALE, perched on a short weathered dead stump, three-quarter "
    "FRONT pose facing slightly left, upright posture, feet gripping the "
    "top of the stump",
    "adult MALE, perched on a slim bare BRANCH, three-quarter FRONT pose "
    "facing slightly left, upright posture, feet gripping the branch").replace(
    "long black tail braced against the rear of the stump",
    "long black tail angled down toward the LOWER-RIGHT CORNER").replace(
    "A slim bare branch rises vertically just beside the bird's RIGHT "
    "flank from top to bottom of the frame; the tail tip crosses naturally "
    "toward the LOWER-RIGHT CORNER (a deliberate relaxed overlap - do not "
    "avoid the corner).",
    "Its perch is a slim bare branch rising vertically just beside the "
    "bird's RIGHT flank: it starts at the TOP of the frame and ends just "
    "ABOVE the lower reserved areas (it must not cross into "
    "them); the tail tip crosses naturally toward the LOWER-RIGHT CORNER "
    "(a deliberate relaxed overlap - do not avoid the corner).")

# Attempt-2 reinforcement for the female head (one-strengthened-retry
# policy, applied pre-emptively after att1 landed a LONG sparrow-like
# bill — the anti-mark — and an engraving register alien to the
# watercolor hero):
HEAD_FEMALE_REINFORCE = (
    "MOST IMPORTANT CORRECTIONS: (1) the bill must be VERY SHORT - about "
    "the LENGTH OF THE EYE'S DIAMETER; a long, pointed, sparrow-like bill "
    "is WRONG. (2) render in SOFT DELICATE WATERCOLOUR WASHS with fine "
    "pencil linework - NOT woodcut, NOT engraving, NOT dense hatching. "
)

# Att4 (owner ruling 2026-10-07: the correction wave STANDS — run-1's
# "looks great" was assessment, not waiver). Targets the att3 defects:
# trunk/talons scene contamination (the body reference's perch leaked
# into the study — a composition breach, not aesthetic), the
# spindly-leaning bill, the scratchy register. The hero's anterior
# crest marking is EXEMPTED (owner: has seen downys with similar head
# markings) — no hero re-roll.
HEAD_AT4_CORRECT = (
    "FURTHER CORRECTIONS: (1) there must be NO tree trunk, NO branch, "
    "NO FEET, NO TALONS anywhere - the study is the HEAD ALONE, a "
    "freestanding motif on the plain ground. (2) the bill must be "
    "STOUT and SHORT with a blunt, CLOSED tip - never needle-thin or "
    "spindly. (3) let soft WATERCOLOUR WASHES dominate the rendering; "
    "linework stays light and supportive, no dense scratchy pencilling. "
)

# Att5 (2026-10-07): att4 REGRESSED to a whole bird on a trunk — the
# whole-body reference is the identified CONTAMINANT (it supplied the
# trunk and talons in att3 AND att4; the model's attention followed
# its larger semantic anchor). Att5: the body ref is REMOVED, the
# head-only imperative leads the prompt (attention front-loading),
# and the conditioning block is singular. Frozen grammar follows.
HEAD_AT5_LEAD = (
    "Make a CLOSE-UP STUDY OF THE BIRD'S HEAD ONLY. There must be NO "
    "body, NO wings, NO tail, NO tree trunk, NO branch, NO feet, NO "
    "talons anywhere in the image - just the head, in near profile, "
    "on a plain ground. "
)
HEAD_SINGLE_REF_COND = (
    "The accompanying photograph shows a real FEMALE Downy Woodpecker "
    "head in near profile - match its anatomy faithfully, ESPECIALLY "
    "the SHORT STOUT BILL (about the eye's diameter, blunt and closed) "
    "and the exact face pattern. Do NOT copy the photograph's "
    "background, colours or viewpoint. "
)

# Treatment arm (owner ruling 2026-10-07): reference-conditioned female
# head. The gen-only control landed a long bill TWICE (att1 unreinforced,
# att2 reinforced) — prompt-space alone cannot carry the species' defining
# bill length; the photograph carries the geometry. Scope per owner:
# DEVELOPMENT CLASS — the web-pasted photo ships no license record and is
# not redistributable; owner replaces it with a provenanced asset before
# anything touches the integration suite.
FEMALE_REF_NAME = "web-female-head-dev.jpg"  # under references/full/
FEMALE_REF2_NAME = "web-female-body-dev.jpg"  # whole-bird companion shot
HEAD_TREAT_COND = (
    "TWO accompanying PHOTOGRAPHS show a real FEMALE Downy Woodpecker: "
    "the FIRST is a head close-up in near profile - the PRIMARY "
    "reference; match its face pattern and ESPECIALLY the short stout "
    "bill (roughly the eye's diameter). The SECOND shows the whole bird "
    "on a trunk - secondary, for head proportions and posture. Produce a "
    "NEW painted study in the plate's hand-lettered style; do NOT copy "
    "either photograph's background, colours or viewpoint. "
)

GHOST_CLAUSE = (
    "Two areas enclosed by DASHED OUTLINES near the bottom of the sheet "
    "are RESERVED: keep them completely BLANK - the bird, its branch and "
    "its tail must not paint inside them. The dashed outlines are "
    "GUIDELINES ONLY and must NOT appear in the finished painting (erase "
    "them with the paper). Only the very tip of the tail may graze the "
    "outer corner of a reserved area, and even that sparingly. "
)

# Wave-6.1 (2026-10-07): the dashed-guide convention is RETIRED — the
# qwen-image model redrew the guides faithfully (the redraw bait), and
# the deterministic erase-after-the-fact campaign plateaued (ledger).
# The owner-updated inference adapter now accepts a HARD edit mask
# (mask_url DATA-URL; white = change, black = untouched; `size` must be
# omitted — acceptance-tested same day, artifacts/qwenpm-d*: an
# all-black mask held a "paint a giant circle" prompt to 0.0% canvas
# change). The keep-out is therefore enforced mechanically; this clause
# carries only the SPATIAL INTENT, in words, with no drawable referent.
MASK_CLAUSE = (
    "Three areas of the sheet are RESERVED and must stay completely "
    "BLANK - the bird, its branch and its tail must not paint inside or "
    "cross them: a wide band across the TOP CENTRE of the sheet "
    "(reserved for the printed title - the branch may meet the top edge "
    "only from the far top-left or top-right corner), and two square "
    "areas at the BOTTOM (reserved for detail plates). Only the very "
    "tip of the tail may graze the outer corner of a bottom reserved "
    "area, and even that sparingly. "
)

# Wave-6.2 (2026-10-07): WING PATTERN ADAPTATION. Owner adjudication:
# the banked u1 wing shows a solid pale-grey fan at the leading edge
# (plus buff tips) that does not exist on the real downy. ROOT CAUSE:
# the frozen WING_BODY DEMANDED it ("a broad pale grey-white panel of
# lesser coverts and scapulars at the leading edge") — qwen rendered
# the sentence literally; u1 softened it enough to pass review. The
# grammar is the journal of record: fix the grammar, not the symptom.
# Conditioner: the owner's in-flight photo (dev class).
WING_OWNER_REF_NAME = "web-downy-wingflight-dev.jpg"  # references/full/
WING_W6_BODY = WING_BODY.replace(
    "white and pale-gold spots - the white marks are short "
    "ROUNDED bars",
    "white spots (creamy-white at most) - the white marks are short "
    "ROUNDED bars").replace(
    "never streaked or tear-shaped; a bold solid black panel over the "
    "inner wing; fine pale edging on the greater coverts; a broad "
    "pale grey-white panel of lesser coverts and scapulars at the "
    "leading edge.",
    "never streaked or tear-shaped; the spots are boldest on the inner "
    "coverts and grow FINER AND SPARSER toward the outer primaries. "
    "Every pale element on this wing is a DISCRETE SPOT or short bar "
    "on a dark feather - there is NO solid white or pale panel "
    "ANYWHERE on the wing, including the leading edge: the lesser "
    "coverts carry the same dense rounded spotting, and the outer "
    "primaries are dusky grey-black with only fine small spots. "
    "Every feather TIP is black - no buff, tan, cream or rusty "
    "pigment on any tip.").replace(
    "restrained palette (jet black, cream, muted brown, pale gold)",
    "restrained palette (jet black, cream, muted brown)")
# Attention front-loading (the head lesson, applied to the wing):
# roll-3 copied the reference's whole in-flight SCENE because the
# wing-alone restriction sat mid-grammar, after the reference
# promises. The imperative leads now.
WING_LEAD = (
    "Produce a study of ONE SPREAD WOODPECKER WING by ITSELF - a "
    "single DETACHED wing, slightly fanned, lying flat on the "
    "paper. There must be NO bird body, NO head, NO bill, NO tail, "
    "NO legs, NO other creature and NO perch anywhere in the image "
    "- the wing ALONE. "
)
WING_SINGLE_REF_COND = (
    "The accompanying photograph shows a real DOWNY WOODPECKER as "
    "a WHOLE bird in flight, both wings fully spread. Use it ONLY "
    "as a wing-pattern reference: match the distribution and scale "
    "of the white spots (bold on the coverts, finer toward the "
    "primaries) and the dusky, dark character of the outer "
    "primaries. Do NOT copy the photograph's bird body, pose, "
    "snow, branches, motion or viewpoint; produce a NEW flat "
    "painterly study of the WING ALONE on the given paper. "
)


def ghost_boxes(pad: float = MASK_PAD):
    gs = []
    for box in (WING_BOX, HEAD_BOX):
        gs.append((max(0.0, box[0] - pad),
                   max(0.0, box[1] - pad),
                   min(float(W), box[2] + pad),
                   min(float(H), box[3] + pad)))
    return gs


def mask_data_url(m: Image.Image) -> str:
    """Encode a full-canvas L mask as the data URL the updated
    adapter demands (it does not fetch http URLs — its own 400
    says so). The mask must be 1:1 with the canvas it accompanies."""
    buf = io.BytesIO()
    m.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(
        buf.getvalue()).decode()


def keep_out_mask_data_url(Wd: int, Hd: int, boxes) -> str:
    """Rectangle keep-out mask (white = change, BLACK =
    untouched), 1:1 with the canvas."""
    m = Image.new("L", (Wd, Hd), 255)
    dr = ImageDraw.Draw(m)
    for (x0, y0, x1, y1) in boxes:
        dr.rectangle([int(x0), int(y0), int(x1), int(y1)], fill=0)
    return mask_data_url(m)


def journal(name: str, text: str) -> None:
    (ART / f"prompt-pilot-{name}.txt").write_text(text + "\n")


# Backend for this pilot round: the owner swapped generation to
# Qwen-Image under memory contention (2026-10-07); sensenova-u1 was
# starved out. The edit dialect is PINNED FROM THE CHANNEL PROBE
# (artifacts/channel-probe.json, field edit_format) — the launch guard
# in main() refuses to fire while it is empty.
PILOT_MODEL = "qwen-image"
# Pinned from channel-probe round 2 (2026-10-07): JSON gen, multipart
# edits with the standard repeated "image" field, raw-bytes responses,
# multi-image conditioning verified (2-image test, 21s warm).
PILOT_EDIT_DIALECT = "multipart:image"

def call_stage(kind: str, prompt: str, size: str,
               refs: list[str] | None = None,
                extra_fields: dict | None = None,
                omit_size: bool = False) -> bytes | None:
    """Production policy: two STAGE attempts, each with its 3x transport
    retries (mirrors run_phase2_gen.run_job) — outlives single-event
    transport storms that exhaust one call() (observed on the wing pass,
    2026-10-07). All stages address PILOT_MODEL with the pinned
    dialect."""
    for attempt in (1, 2):
        img = call(kind, prompt, size, refs, model=PILOT_MODEL,
                   edit_dialect=PILOT_EDIT_DIALECT or None,
                   extra_fields=extra_fields, omit_size=omit_size)
        if img is not None:
            return img
    return None


def log_entry(**kw) -> None:
    LOG.open("a").write(json.dumps(kw, ensure_ascii=False) + "\n")
    print(json.dumps(kw, ensure_ascii=False), flush=True)


def cutout_figure(img: Image.Image, lo: int = 12, hi: int = 44,
                  grow: int = 5, feather: int = 5) -> Image.Image:
    """Full-canvas alpha cutout of the figure (same ramp as the frozen
    segment_silhouette — lo/hi graded ramp + enclosure hole-fill + grow
    + feather) but UNCROPPED, for in-place pasting."""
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
    return Image.merge("RGBA", [*rgb.split(), a])


def substrate_noise_lo(img: Image.Image) -> int:
    """Measured mottle noise floor of the MASTER substrate: the luma-dist
    from its own ground at which 99% of S's pixels sit below. The hero
    cutout's `lo` is floored at noise_p99+4 so that — on a SHOUT pass —
    paper mottling does not earn alpha and smear a foreign texture over
    the plate. On a whisper pass this stays near the study-tuned 12.
    (Escalation if it proves insufficient: the u1 binary-mask cutout,
    owner design step 6.)"""
    rgb = img.convert("RGB")
    paper = bg_color(rgb)
    solid = Image.new("RGB", rgb.size, paper)
    dc = [ImageChops.difference(rgb.split()[i], solid.split()[i])
          for i in range(3)]
    dist = ImageChops.lighter(ImageChops.lighter(dc[0], dc[1]), dc[2])
    hd = dist.histogram()
    tot = sum(hd)
    cum = 0
    for v in range(256):
        cum += hd[v]
        if cum >= 0.99 * tot:
            return v
    return 255


def undraw_dashes(base: Image.Image, S: Image.Image,
                  boxes: list[tuple]) -> int:
    """Restore master-S pixels over the EXACT dash geometry (we drew the
    dashes: same deterministic walk, dilated 3px), but only where S is
    paper (bright) and base has gone dark (dash residue or a redrawn
    line). Returns the number of repaired pixels."""
    ps = S.convert("L").load()
    pb = base.convert("L").load()
    sb, db = S.load(), base.load()
    repaired = 0
    colour = (128, 118, 100)
    for (x0, y0, x1, y1) in boxes:
        for (sx, sy), (ex, ey) in (((x0, y0), (x1, y0)), ((x0, y1), (x1, y1)),
                                   ((x0, y0), (x0, y1)), ((x1, y0), (x1, y1))):
            total = max(abs(ex - sx), abs(ey - sy))
            travelled = 0.0
            while travelled < total:
                seg = min(20, total - travelled)  # dash=20 gap=14 (as drawn)
                for t in range(max(1, int(seg))):
                    tt = travelled + t / max(1, int(seg))
                    fx = int(round(sx + (ex - sx) * tt / total))
                    fy = int(round(sy + (ey - sy) * tt / total))
                    for dxo in range(-3, 4):
                        for dyo in range(-3, 4):
                            xx, yy = fx + dxo, fy + dyo
                            if 0 <= xx < W and 0 <= yy < H \
                                    and ps[xx, yy] > 200 \
                                    and pb[xx, yy] < 205:
                                base.putpixel((xx, yy), sb[xx, yy])
                                repaired += 1
                travelled += seg + 14
    del colour
    return repaired


def erase_dash_tone(base: Image.Image, S: Image.Image,
                    boxes, band: int = 30) -> int:
    """Remove the qwen-image RE-RENDER of the dashed guidelines (run-1
    finding: 6.95% of the ghost-rim band survived the 3px un-draw;
    v1 under-shot at 4.90% because its sat < 28 guard sat EXACTLY on
    the guide colour's own saturation (128,118,100 -> 28) and its
    lum floor of 140 spared the model's stronger redraw). v2 widens
    the window (lum 100-218, sat < 45, dev > 10, S paper >= 198) and
    relies on restore_hero_in_band() to bring the hero's branch/tail
    back wherever the erase nibbled them — the hero alpha is the
    ground truth, so the erase can be aggressive."""
    SL = S.convert("L").load()
    BL = base.convert("L").load()
    Br, Bg, Bb = [b.load() for b in base.split()[:3]]
    sb = S.load()
    Wd, Hd = base.size
    repaired = 0
    for (bx0, by0, bx1, by1) in boxes:
        x0, y0 = int(bx0), int(by0)
        x1, y1 = int(min(bx1, float(Wd))), int(min(by1, float(Hd)))
        strips = [
            (x0, max(0, y0 - band), x1, min(Hd, y0 + band)),
            (x0, max(0, y1 - band), x1, min(Hd, y1 + band)),
            (max(0, x0 - band), y0, min(Wd, x0 + band), y1),
            (max(0, x1 - band), y0, min(Wd, x1 + band), y1),
        ]
        for (sx0, sy0, sx1, sy1) in strips:
            for y in range(sy0, sy1):
                for x in range(sx0, sx1):
                    sl, bl = SL[x, y], BL[x, y]
                    # v3 (diag 2026-10-07): the v2 sl >= 198 guard SKIPPED
                    # the vignetted plate-edge strips entirely (S luma
                    # ~190-195 at the bottom rim) — the dashes there
                    # survived 100%. S is pure paper EVERYWHERE (no
                    # figure), so the guard becomes RELATIVE: the dash
                    # is a darkening of the local paper. Deep hero ink
                    # (branch dl>60, tail) is spared by the upper bound;
                    # restore_hero_in_band mops up any fringe nibble.
                    dl = sl - bl
                    # v3b: strong-ink dash segments (dl up to ~140)
                    # joined the erasable set — same reasoning as the
                    # alpha-scrub v2; branch protected by saturation.
                    if not (8 <= dl <= 140):
                        continue
                    if not (95 <= bl <= 230):
                        continue
                    r, g, b = Br[x, y], Bg[x, y], Bb[x, y]
                    if max(r, g, b) - min(r, g, b) >= 45:
                        continue
                    base.putpixel((x, y), sb[x, y])
                    repaired += 1
    return repaired


def _rim_strips(boxes, band: int, Wd: int, Hd: int):
    for (bx0, by0, bx1, by1) in boxes:
        x0, y0 = int(bx0), int(by0)
        x1, y1 = int(min(bx1, float(Wd))), int(min(by1, float(Hd)))
        yield (x0, max(0, y0 - band), x1, min(Hd, y0 + band))
        yield (x0, max(0, y1 - band), x1, min(Hd, y1 + band))
        yield (max(0, x0 - band), y0, min(Wd, x0 + band), y1)
        yield (max(0, x1 - band), y0, min(Wd, x1 + band), y1)


def _rim_mask(boxes, band: int, Wd: int, Hd: int) -> Image.Image:
    m = Image.new("L", (Wd, Hd), 0)
    dr = ImageDraw.Draw(m)
    for strip in _rim_strips(boxes, band, Wd, Hd):
        dr.rectangle(list(strip), fill=255)
    return m


def scrub_dash_alpha(fig: Image.Image, boxes, band: int = 30):
    """SELF-DEFEAT FIX (found 2026-10-07, run 3): the hero model
    redrew the dashed guidelines INSIDE the hero output, and the
    cutout ramp (lo19/hi51) grants strong dashes FULL alpha — so
    restore_hero_in_band re-added the very grid the S-restores had
    just erased (dash survival ROSE when the reseat shipped).
    Scrub the rim strips of fig's alpha where its pixel is dash-toned:
    mid-dist (20<d<80: deep figure ink d>80 and paper-tone fringe
    d<20 pass), mid-luma, low saturation. Returns (fig, n_zeroed)."""
    rgb = fig.convert("RGB")
    paper = bg_color(rgb)
    solid = Image.new("RGB", rgb.size, paper)
    dc = [ImageChops.difference(rgb.split()[i], solid.split()[i])
          for i in range(3)]
    dist = ImageChops.lighter(ImageChops.lighter(dc[0], dc[1]), dc[2])
    a = fig.split()[3].copy()
    ap, dp = a.load(), dist.load()
    lp = rgb.convert("L").load()
    rp, gp, bp = [b.load() for b in rgb.split()[:3]]
    n = 0
    for (sx0, sy0, sx1, sy1) in _rim_strips(boxes, band, a.width,
                                             a.height):
        for y in range(sy0, sy1):
            for x in range(sx0, sx1):
                # v2: the model redraws SOME dash segments in strong
                # ink (experiment max ~130 luma -> dist ~100); the v1
                # d<80 bound classified those as figure. The sat guard
                # carries the branch (warm, sat >= 45) either way.
                d = dp[x, y]
                if not (20 < d < 140):
                    continue
                lv = lp[x, y]
                if not (100 <= lv <= 225):
                    continue
                r, g, b = rp[x, y], gp[x, y], bp[x, y]
                if max(r, g, b) - min(r, g, b) >= 45:
                    continue
                ap[x, y] = 0
                n += 1
    outs = [rgb.split()[0], rgb.split()[1], rgb.split()[2], a]
    return Image.merge("RGBA", outs), n


def restore_hero_in_band(base: Image.Image, fig: Image.Image,
                          boxes, band: int = 30) -> None:
    """Bring the hero figure back over the erased rim strips — the
    branch and tail are the only hero content living in those strips,
    and the alpha paste is idempotent where the erase did not bite."""
    Wd, Hd = base.size
    am = ImageChops.multiply(fig.split()[3],
                             _rim_mask(boxes, band, Wd, Hd))
    base.paste(fig, (0, 0), am)


def main() -> None:
    if PILOT_MODEL != "sensenova-u1" and not PILOT_EDIT_DIALECT:
        raise SystemExit(
            "channel not pinned: set PILOT_EDIT_DIALECT from "
            "artifacts/channel-probe.json (edit_format) before relaunch")
    t0 = time.time()
    S = Image.open(S_PATH).convert("RGB")
    assert S.size == (W, H), S.size
    print(f"S = {S.size} (reused from substrate experiment)", flush=True)
    gb = ghost_boxes()                  # study keep-outs (+ the band ops)
    gb_mask = gb + [TITLE_MASK_BOX]     # mask additionally forbids the title band
    print(f"keep-out mask boxes (+{MASK_PAD:.0f}px studies, +title band): "
          f"{[tuple(round(v) for v in g) for g in gb_mask]}", flush=True)

    # Resume-friendly: a stage with an existing artifact is not re-paid
    # (the image slot is expensive and generations are non-deterministic).
    # B: female head — TREATMENT ARM (edit, flat — proven cutout
    # feedstock), reference-conditioned on the owner-supplied female
    # photograph (dev-only class, see FEMALE_REF_NAME).
    h_path = ART / "pilot-head-female.png"
    refp = HERE / "references" / "full" / FEMALE_REF_NAME
    p_head = (HEAD_AT5_LEAD + HEAD_SINGLE_REF_COND + HEAD_FEMALE_BODY
              + HEAD_FEMALE_REINFORCE + FLAT_CONTRACT)
    journal("head-female-att5-singleref", p_head)
    if h_path.exists():
        h_png = h_path.read_bytes()
        log_entry(stage="head-female", kind="RESUMED (artifact exists)")
    elif not refp.exists():
        # Banking window: wing + hero do not depend on the head, and
        # holding u1 resident through the owner-photo wait beats paying
        # a fresh load later. If the head is still missing at assembly,
        # the run stops there (exit 3) — no headless composites.
        h_png = None
        log_entry(stage="head-female", kind="WAITING-FOR-REF",
                  ref=str(refp),
                  note="wing+hero bank first; relaunch completes head+"
                       "assembly")
    else:
        t1 = time.time()
        # att5: SINGLE reference — the body shot is the trunk/talon
        # contaminant (att3, att4). The head close-up alone anchors it.
        h_png = call_stage("edit", p_head, "1200x1200",
                           [_ref_b64(FEMALE_REF_NAME)])
        if h_png is None:
            raise SystemExit("head ref-conditioned edit failed")
        h_path.write_bytes(h_png)
        log_entry(stage="head-female", kind="edit(att5 single-ref)",
                  size="1200x1200", ref=FEMALE_REF_NAME,
                  elapsed_s=round(time.time() - t1, 1), bytes=len(h_png),
                  prompt="prompt-pilot-head-female-att5-singleref.txt")

    # C: wing — WAVE-6.2 (2026-10-07): PATTERN FIX. The banked u1
    # wing carried a solid pale leading-edge panel the species does
    # not have (grammar root-cause — WING_BODY demanded it; the
    # owner's in-flight reference photo adjudicated it). Roll-2 was
    # paid this same hour on the OLD spec by accident (runner
    # launched before the fix landed) and is archived as
    # pilot-wing-roll2-oldspec-qwen.png — datum: qwen reproduces
    # the panel from the old grammar, as expected. Roll-3 (this):
    # fixed grammar + the owner's photo as the SINGLE pattern
    # reference (single-ref lesson from the head). Retires the
    # last u1-fed asset — the plate becomes single-backend.
    # Roll-3 paid but copied the reference's whole in-flight scene
    # (archived as pilot-wing-roll3-scene-copy-qwen.png); roll-4
    # front-loads the wing-alone imperative.
    ww, wh = 1200, 900
    wx0, wy0 = (W - ww) // 2, (H - wh) // 2
    s_crop = S.crop((wx0, wy0, wx0 + ww, wy0 + wh))
    s_crop.save(ART / "pilot-wing-scrop.png")
    p_wing = (WING_LEAD + REF_PREFIX + WING_SINGLE_REF_COND
              + WING_W6_BODY
              + W6_SUBSTRATE)
    journal("wing-leadsentence", p_wing)
    w_path = ART / "pilot-wing.png"
    if w_path.exists():
        w_png = w_path.read_bytes()
        log_entry(stage="wing", kind="RESUMED (artifact exists)")
    else:
        t2 = time.time()
        w_png = call_stage("edit", p_wing, f"{ww}x{wh}",
                           [b64_jpeg(s_crop, 1200),
                            _ref_b64(WING_OWNER_REF_NAME)])
        if w_png is None:
            raise SystemExit("wing edit failed")
        w_path.write_bytes(w_png)
        log_entry(stage="wing", kind="edit(leadsentence+single-ref)",
                  size=f"{ww}x{wh}", ref=WING_OWNER_REF_NAME,
                  elapsed_s=round(time.time() - t2, 1), bytes=len(w_png),
                  prompt="prompt-pilot-wing-leadsentence.txt")

    # D: hero — WAVE-6.1 (2026-10-07): edit on CLEAN S (no dashed
    # guides — they were the redraw bait) + HARD keep-out mask. The
    # run-1 hero is quarantined as pilot-hero-run1-dashes.png (instant
    # fallback). Canvas travels at NATIVE resolution so the mask stays
    # 1:1 with it; `size` is omitted (adapter: canvas follows image 1).
    her = S.copy()
    her.save(ART / "pilot-hero-scrop.png")
    # wave-6.6 (owner ruling 2026-10-09): production-shape hero prompt -
    # built from the vendored plate_prompt() skeleton, zero keepout prose
    # (the mask alone enforces keepouts). See the builder's docstring.
    import fixtures as _fxh  # noqa: E402
    _sph, _profh = _fxh.species(), _fxh.profile()
    p_hero = hero_prompt_production_shape(_sph.common_name,
                                          _sph.scientific_name,
                                          _profh)
    journal("hero-mask", p_hero)
    hr_path = ART / "pilot-hero.png"
    if hr_path.exists():
        hr_png = hr_path.read_bytes()
        log_entry(stage="hero", kind="RESUMED (artifact exists)")
    else:
        t3 = time.time()
        # wave-6.3 (owner): keep-out = the studies' ACTUAL silhouette
        # footprints (same placement as the paste, feather + dilate
        # guard) + the title band - not the bounding boxes: strictly
        # less imposed on the hero's allowed space.
        # wave-6.4 ARMS HERE (blocked on bridge change (b)): pass
        # size="1760x2368" ALONGSIDE the mask. Pixel-budget reading
        # (owner deep-read: the "2048" is a ~4.2MP TOTAL budget, not a
        # long-edge cap; 1760x2368 = 4.17MP, both dims mult-of-32): the
        # hero renders PLATE-NATIVE - cut on it directly, zero resize,
        # the interpolation thread dissolves. Today's contract forces
        # size omission on the mask path, leaving the hero at the
        # 896x1184 default - the root of the 100%-zoom "hash" report.
        mk = study_keepout_mask(
            (W, H), 1.0,
            [(WING_BOX, ART / "pilot-wing.png"),
             (HEAD_BOX, ART / "pilot-head-female.png")],
            extra_boxes=[TITLE_MASK_BOX], dilate=24)
        hr_png = call_stage("edit", p_hero, f"{W}x{H}",
                            [b64_jpeg(her, H),
                             _ref_b64("wiki-downey-male-a.jpg"),  # harvested name (manifest sha-verified)
                             _ref_b64("aab-hero-stump.jpg")],
                            extra_fields={"mask_url": mask_data_url(mk)},
                            omit_size=True)
        if hr_png is None:
            raise SystemExit("hero edit failed")
        hr_path.write_bytes(hr_png)
        log_entry(stage="hero",
                  kind=("edit(prodshape-prompt+clean-S+"
                        "silhouette-keepout+2refs)"),
                  size="native(1760x2368)",
                  mask="sil(2 studies)+title band (no keepout prose)",

                  elapsed_s=round(time.time() - t3, 1),
                  bytes=len(hr_png), prompt="prompt-pilot-hero-mask.txt")
    hr = Image.open(io.BytesIO(hr_png)).convert("RGB")
    print(f"hero raster as received: {hr.size} (adapter bucket; "
          f"plate {W}x{H})", flush=True)

    # E: deterministic assembly ------------------------------------------
    lo_floor = max(12, substrate_noise_lo(S) + 4)
    print(f"hero cutout lo floor = {lo_floor} "
          f"(master-S mottle p99 anchored)", flush=True)
    base = S.copy()
    # wave-6.3: cut on the RECEIVED raster (ramp thresholds are
    # scale-invariant luma distances; grow/feather track the scale so
    # the PLATE-scale edge behaviour is unchanged), then ONE LANCZOS
    # resize of the RGBA. Old chain: default bicubic RGB upscale first,
    # cut after - double interpolation amplifying the model's block
    # noise (the "hash" at 100% zoom). The raster itself is the next
    # step: the adapter buckets ~1.06MP by aspect only (probe_bucket
    # 2026-10-08) - supersampling is an adapter-side change.
    k = hr.width / W
    fig = cutout_figure(hr, lo=lo_floor, hi=max(44, lo_floor + 32),
                        grow=max(1, int(round(5 * k))),
                        feather=max(1, int(round(5 * k))))
    if fig.size != (W, H):
        fig = fig.resize((W, H), Image.LANCZOS)
    fig, scrubbed = scrub_dash_alpha(fig, gb)
    print(f"dash alpha scrubbed out of the hero cutout: {scrubbed}px",
          flush=True)
    base.paste(fig, (0, 0), fig.split()[3])
    # ORDER MATTERS (run-1 slips): (a) un-draw runs BEFORE the studies
    # so S-restore cannot punch holes in pasted study ink; (b) the
    # hero-only intrusion audit runs before the studies too, or it
    # measures study presence inside its own zones.
    repaired = undraw_dashes(base, S, gb)
    tone_removed = erase_dash_tone(base, S, gb)
    restore_hero_in_band(base, fig, gb)  # branch/tail back over the band
    print(f"dash corridor: {repaired} dark-px + {tone_removed} "
          f"tone-px restored from master S, hero re-seated in band",
          flush=True)
    hero_only = audit_zone_ink(
        base, {f"hero-only zone{i} (+{MASK_PAD:.0f}px)": g
               for i, g in enumerate(gb)})
    paste_study(base, WING_BOX, ART / "pilot-wing.png", bg_color(base))
    if h_png is None:
        # Banking pass: no head yet (waiting on the owner photo). Emit
        # an explicitly-labeled PARTIAL — hero + wing on true S, head
        # zone vacant — and stop. The canonical artifact only ever
        # exists with all three figures.
        audits = hero_only
        base.save(ART / "pilot-plate-artwork-headpending.png")
        prev = base.convert("RGB")
        tw = 1000
        prev = prev.resize((tw, int(prev.height * tw / prev.width)))
        prev.save("/tmp/opencode/pilot-plate-headpending-preview.jpg",
                  quality=88)
        log_entry(stage="assembly", kind="PARTIAL (head pending)",
                  undrawn_dash_pixels=repaired, audits=audits,
                  elapsed_total_min=round((time.time() - t0) / 60, 1),
                  note="canonical artwork withheld until the treatment "
                       "head lands; relaunch completes it")
        print("\nBANKED PARTIAL (head pending): "
              "artifacts/pilot-plate-artwork-headpending.png", flush=True)
        raise SystemExit(3)
    paste_study(base, HEAD_BOX, ART / "pilot-head-female.png",
                bg_color(base))
    # F: TEXT + CHROME (wave-6 text stage, 2026-10-07; ratified design):
    #   * river seeded with the hero's EXACT cutout alpha (wash-proof);
    #   * fit/prepare budgets driven by MEASURED corridor capacity
    #     (dry-run flow simulation), not the static box width — the
    #     wave-5 blow-up root;
    #   * Overflow RAISED instead of a silent draw on a crowded band;
    #   * feathered substrate-paper backing under every line + the title
    #     band (owner step 8).
    # Deterministic + local; the LLM reword-to-fit escape is cached,
    # journaled, and only fires when a section misses the capacity-fit
    # budget. Stamps precede the Draw (canvas-mutation discipline).
    import fixtures as _fx  # noqa: E402  (lazy: adds controller SRC path)
    prof = _fx.profile()
    sp = _fx.species()
    paint_stamps(base, stamp_grid_plan(prof))
    d_vec = ImageDraw.Draw(base)
    fit_report: dict = {}
    changes = vector_pass(d_vec, base, prof, sp, "caveat", flow=True,
                          hero_alpha=fig.split()[3], backing=True,
                          paper=bg_color(base), report=fit_report,
                          layout_mode="vision")
    fit_str = " | ".join(
        f"{z}: scale={r['scale']}, margin {r['margin_px']:.0f}px"
        + (f", SALVAGED (reworded {r['reworded']})" if r.get("salvaged")
           else "")
        for z, r in fit_report.items() if isinstance(r, dict)
        and "scale" in r)
    print(f"text stage: flow(dry-run-sim fit, alpha-seeded) + backing;",
          flush=True)
    lay = fit_report.get("layout")
    if lay:
        print("vision layout: " + " | ".join(
            f"box{i}[{b['bbox'][0]:.2f},{b['bbox'][1]:.2f}-"
            f"{b['bbox'][2]:.2f},{b['bbox'][3]:.2f}] "
            f"{'+'.join(b['segments'])}"
            for i, b in enumerate(lay["boxes"]))
            + f"  ({lay['source']})", flush=True)
    print(f"flow fit: {fit_str}; "
          f"reworded={sorted(c['section'] for c in changes) or 'none'}",
          flush=True)
    (ART / "pilot-plate-artwork.reword.json").write_text(
        json.dumps({"plate": "pilot-plate-artwork.png", "style": "caveat",
                    "changes": changes,
                    **({} if changes else {"note":
                        "as-written: zero reword (wave-6.5 vision-layout "
                        "plate; the pre-fix river fog had made the fixed "
                        "zones under-capacious. Sealed-era audit with the "
                        "behavior condensation preserved at git f870af6)"})},
                    indent=1, ensure_ascii=False))
    audits = hero_only
    base.save(ART / "pilot-plate-artwork.png")
    prev = base.convert("RGB")
    tw = 1000
    prev = prev.resize((tw, int(prev.height * tw / prev.width)))
    prev.save("/tmp/opencode/pilot-plate-artwork-preview.jpg", quality=88)
    log_entry(stage="assembly", kind="deterministic+text",
              text_mode="flow(alpha-seeded,dry-run-sim-fit,overflow-raises,"
                        "paper-backing)",
              flow_fit=fit_report,
              reworded=sorted(c["section"] for c in changes) or None,
              undrawn_dash_pixels=repaired, audits=audits,
              elapsed_total_min=round((time.time() - t0) / 60, 1))
    print(f"\nPIL TOTAL {time.time() - t0:.0f}s — artwork: "
          f"artifacts/pilot-plate-artwork.png | preview: "
          f"/tmp/opencode/pilot-plate-artwork-preview.jpg", flush=True)


if __name__ == "__main__":
    main()
