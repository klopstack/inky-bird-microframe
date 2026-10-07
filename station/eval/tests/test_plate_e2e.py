"""End-to-end golden tests — wave-5.2 grammar: compose determinism,
overflow/reword guards (LLM rewording is stubbed, never live-called),
and imaging smoke checks. Uses the t11 hero + t12 studies from
artifacts/ (wave-4 outputs frozen in git)."""
from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

from plate import reword  # noqa: E402
from plate import compose  # noqa: E402
from plate.constants import (COL_X0, COL_X1, COL_Y0, COL_Y1, H, STYLES,  # noqa: E402
                             W)
from plate.fonts import Pen  # noqa: E402
from plate.imaging import brush_stamp, paste_study  # noqa: E402
from plate.text_panels import (Overflow, draw_left_static, fit_pen,  # noqa: E402
                               left_blocks, prepare)

ART = HERE / "artifacts"
SRC = ART / "t11-u1-illustration.png"
WING = ART / "t12-wing-study.png"
HEAD = ART / "t12-head-study.png"

# Local miniature profile — data, not code (D-024). Shapes match
# artifacts/profile-low.json; values intentionally independent of it.
PROFILE = {
    "family": "Picidae",
    "measurements": {"length": "5.5\u20136 in (\u224814\u201315 cm)",
                     "wingspan": "7.5\u20138.5 in (\u224819\u201322 cm)",
                     "weight": "0.7\u20131.2 oz (\u224820\u201334 g)"},
    "habitat": "Open deciduous woods and suburban yards.",
    "behavior": "Drums on dead wood and excavates bark; pairs feed together.",
    "field_marks": ["Small compact woodpecker", "Bill shorter than head"],
    "palette": ["Jet black", "Pure white", "Crimson red (males)",
                "Slate grey (tarsal skin and feet)"],
}
SPECIES = types.SimpleNamespace(common_name="Downy Woodpecker",
                                scientific_name="Dryobates pubescens")

requires_src = pytest.mark.skipif(not SRC.exists(), reason="needs t11 artifact")
COL_AVAIL = COL_X1 - (COL_X0 + 16) - 16


# ---------------------------------------------------------------- compose ---
@requires_src
def test_compose_double_run_byte_identical(tmp_path):
    a, b = tmp_path / "a.png", tmp_path / "b.png"
    kw = dict(alpha=0.0, feather=0, flow=True, wing=WING, head=HEAD)
    compose(SRC, PROFILE, SPECIES, a, "caveat", **kw)
    compose(SRC, PROFILE, SPECIES, b, "caveat", **kw)
    assert a.read_bytes() == b.read_bytes()


@requires_src
def test_compose_style_variants_differ_but_stable(tmp_path):
    a1, a2, b1 = (tmp_path / n for n in ("s1a.png", "s1b.png", "s2.png"))
    kw = dict(alpha=0.0, feather=0, flow=False)
    compose(SRC, PROFILE, SPECIES, a1, "caveat", **kw)
    compose(SRC, PROFILE, SPECIES, a2, "caveat", **kw)
    compose(SRC, PROFILE, SPECIES, b1, "kalam", **kw)
    assert a1.read_bytes() == a2.read_bytes()
    assert a1.read_bytes() != b1.read_bytes()


@requires_src
def test_rgba_hero_flattens_to_paper_base(tmp_path):
    rgba = Image.open(SRC).convert("RGBA")
    rgba.save(tmp_path / "rgba.png")
    out = tmp_path / "flat.png"
    compose(tmp_path / "rgba.png", PROFILE, SPECIES, out, "caveat",
            alpha=0.0, flow=False)
    assert Image.open(out).mode == "RGB"


# ------------------------------------------------------------- imaging ------
def test_silhouette_study_blend_measured_anchors():
    # Study: paper 340x200 with a dark subject rect inset 40/30 px. Box
    # (100,100,400,300). Anchors MEASURED 2026-10-06: paper sum 737,
    # subject-core sum 106, ~6 px feather ramp at each silhouette edge
    # (edges land at ~y 127/268, ~x 122/374 after contain-fit).
    study = Image.new("RGB", (340, 200), (250, 247, 240))
    ImageDraw.Draw(study).rectangle([40, 30, 300, 170], fill=(20, 20, 20))
    study.save("/tmp/_sil_study.png")
    c = Image.new("RGB", (500, 400), (250, 247, 240))
    paste_study(c, (100, 100, 400, 300), "/tmp/_sil_study.png",
                (250, 247, 240))
    px = c.load()
    col = [sum(px[250, y]) for y in range(100, 300)]  # index = y-100
    assert col[14] > 700            # y=114: paper band above the subject
    assert col[100] < 200           # y=200: subject core
    assert col[174] > 650           # y=274: paper again below
    # the silhouette's feathered edge: a monotone ramp from paper to core
    # must cross the mid-tones within a narrow window at each edge
    assert any(200 < v < 650 for v in col[24:40])     # top edge  y 124..139
    assert any(200 < v < 650 for v in col[156:180])   # bottom   y 256..279
    assert sum(px[104, 200]) > 700    # left of the subject
    assert sum(px[130, 200]) < 200    # inside past the left feather
    assert sum(px[60, 60]) > 730      # far corner: untouched paper
    assert sum(px[450, 360]) > 730


def test_segment_closes_interior_ground_tone_holes():
    # Enclosed paper-tone islands (the head study's white throat/crown are
    # near-paper) must stay SUBJECT after segmentation — the owner-reported
    # erosion that let the hero branch show through the head.
    from plate.imaging import segment_silhouette
    s = Image.new("RGB", (320, 240), (250, 247, 240))
    d = ImageDraw.Draw(s)
    d.ellipse([50, 30, 270, 210], fill=(25, 25, 25))     # dark "head"
    d.ellipse([130, 90, 210, 170], fill=(250, 247, 240))  # paper-tone island
    s.save("/tmp/_sil_hole.png")
    seg = segment_silhouette(Image.open("/tmp/_sil_hole.png"))
    a = seg.split()[3]
    ac = a.load()
    assert ac[a.width // 2, a.height // 2] > 200  # island: closed, subject
    assert ac[2, 2] < 60                          # corner: true background


def test_ground_flat_gate_discriminates_contract_assets():
    # D-028: the gate polices FLATNESS — a clean flat ground passes, a
    # textured/vignetted ground (the t12-era failure mode) must not.
    from PIL import ImageChops, ImageFilter
    from ground_check import ground_flat
    c = Image.new("L", (400, 300), 245)
    ImageDraw.Draw(c).ellipse([150, 90, 250, 210], fill=30)
    c.save("/tmp/_gc_flat_test.png")
    v = Image.new("L", (400, 300), 0)
    ImageDraw.Draw(v).rectangle([26, 20, 374, 280], fill=255)
    v = v.filter(ImageFilter.GaussianBlur(40))
    ImageChops.multiply(c, v).save("/tmp/_gc_vig_test.png")
    assert ground_flat("/tmp/_gc_flat_test.png")["passed"] is True
    r = ground_flat("/tmp/_gc_vig_test.png")
    assert r["passed"] is False
    assert r["sigma"] > 10 and r["outlier_frac"] > 0.2


def test_tight_crop_shrinks_wrap_of_content_with_pad():
    # Owner 2026-10-06: shrink-wrap / auto-crop the studies before they are
    # applied — alpha haze and empty margin must not inflate the crop.
    from PIL import ImageChops
    from plate.imaging import tight_crop
    img = Image.new("RGBA", (400, 300), (0, 0, 0, 0))
    ImageDraw.Draw(img).rectangle([150, 100, 250, 200], fill=(20, 20, 20, 255))
    haze = Image.new("L", (400, 300), 30)                    # sub-threshold
    img = Image.merge("RGBA",
                      [*img.split()[:3], ImageChops.lighter(img.split()[3], haze)])
    out = tight_crop(img)
    # rectangle() is inclusive -> 101x101 content -> 101 + 2*8 pad
    assert out.size == (117, 117)
    po = out.load()
    assert po[out.width // 2, out.height // 2][3] == 255      # content centre
    assert po[out.width // 2, out.height // 2][:3] == (20, 20, 20)
    blank = Image.new("RGBA", (50, 40), (0, 0, 0, 0))
    assert tight_crop(blank) is blank                         # no content: noop


def test_tight_crop_escapes_border_artifacts_by_threshold_escalation():
    # Frame-vignette shadow (strong alpha touching the image border) must
    # not win the crop: the threshold escalates until the box detaches.
    from plate.imaging import tight_crop
    img = Image.new("RGBA", (400, 300), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rectangle([150, 90, 250, 190], fill=(20, 20, 20, 255))    # subject
    d.rectangle([0, 260, 399, 299], fill=(90, 90, 90, 190))     # border shadow
    out = tight_crop(img)
    # shadow excluded: crop is the subject (+8 pad), not the full frame
    assert out.size == (117, 117)                               # 101 + 16
    assert out.split()[3].getbbox()[3] <= 117                   # no border ink


def test_faint_contour_strips_block_the_enclosure_flood():
    # Regression (owner 2026-10-06): raising lo to 22 in wave 5.4 made
    # faint contour transparent, leaking the enclosure flood and flushing
    # the head interior. Synthetic: a paper-interior "head" ringed by dark
    # contour with ONE faint pencil strip (max-channel dist ~17: above the
    # 10 that must protect it, below the 22 that leaked it). With lo=10
    # the strip seals the ring and the white interior survives; with the
    # old 22 it is transparent and the flood flushes the interior (empirically
    # verified during test authoring).
    from plate.imaging import segment_silhouette
    paper = (250, 247, 240)
    s = Image.new("RGB", (340, 320), paper)
    d = ImageDraw.Draw(s)
    d.ellipse([70, 40, 270, 240], fill=(25, 25, 25))     # dark outer mass
    d.ellipse([110, 80, 230, 200], fill=paper)           # white interior
    d.ellipse([130, 100, 155, 125], fill=(25, 25, 25))   # interior feature
    d.arc([70, 40, 270, 240], 180, 270, fill=(233, 232, 230), width=84)
    seg = segment_silhouette(s)
    a = seg.split()[3].load()
    assert a[seg.width // 2, seg.height // 2] > 200      # interior sealed
    assert a[2, 2] < 60                                  # true background


def test_match_paper_maps_ground_exactly_to_plate_colour():
    # Owner ruling (2026-10-06): the paper showing around a study must be
    # EXACTLY the page colour.
    from plate.imaging import match_paper
    study_paper, plate_paper = (250, 247, 240), (247, 243, 231)
    s = Image.new("RGB", (200, 120), study_paper)
    ImageDraw.Draw(s).rectangle([30, 20, 170, 100], fill=(20, 25, 30))
    out = match_paper(s, study_paper, plate_paper)
    po = out.load()
    for ch, tgt in enumerate(plate_paper):       # ground transfers exactly
        assert abs(po[10, 10][ch] - tgt) <= 1
    assert sum(po[100, 60]) < 120                 # ink stays ink
    assert list(match_paper(s, study_paper,
                            plate_paper).getdata()) == list(out.getdata())


def test_brush_stamp_deterministic_pixels():
    outs = []
    for _ in range(2):
        c = Image.new("RGB", (400, 400), (250, 247, 240))
        brush_stamp(c, 200, 200, 66, "Crimson red", (158, 27, 30))
        outs.append(c.tobytes())
    assert outs[0] == outs[1]


def test_brush_stamp_borderless_feathered():
    c = Image.new("RGB", (400, 400), (250, 247, 240))
    brush_stamp(c, 200, 200, 66, "Crimson red", (158, 27, 30))
    px = c.load()
    core = px[200, 200]
    out_ = px[200 + 70, 200]
    assert abs(core[0] - 158) < 60
    assert out_[0] > 240 and abs(out_[0] - out_[1]) < 8  # unchanged paper


# ------------------------------------------------------- layout/overflow ----
def test_left_column_overflow_fails_loud(monkeypatch):
    # Offline guard ensures any accidental model call raises instantly.
    monkeypatch.setenv("PLATE_REWORD_OFFLINE", "1")
    big = dict(PROFILE, field_marks=["word " * 60] * 40)
    img = Image.new("RGB", (W, H), (250, 247, 240))
    d = ImageDraw.Draw(img)
    blocks = left_blocks(big)
    pen = fit_pen(d, Pen(STYLES["caveat"]), blocks, COL_Y1 - COL_Y0,
                  COL_AVAIL, "static")
    with pytest.raises((Overflow, reword.RewordError)):
        prepare(d, pen, blocks, COL_Y1 - COL_Y0, COL_AVAIL, "caveat")


def test_downy_profile_prepares_without_rewording(monkeypatch):
    # Canary: the real fixture densities fit as-written at full scale, so
    # the e2e renders above are hermetic (no model, byte-identical).
    monkeypatch.setenv("PLATE_REWORD_OFFLINE", "1")
    img = Image.new("RGB", (W, H), (250, 247, 240))
    d = ImageDraw.Draw(img)
    blocks = left_blocks(PROFILE)
    pen = fit_pen(d, Pen(STYLES["caveat"]), blocks, COL_Y1 - COL_Y0,
                  COL_AVAIL, "static")
    prep, changes = prepare(d, pen, blocks, COL_Y1 - COL_Y0, COL_AVAIL,
                            "caveat")
    assert changes == []
    draw_left_static(d, pen, prep)  # must not raise


# ------------------------------------------------------ reword (stubbed) ----
def _d_ft():
    img = Image.new("RGB", (400, 100), (250, 247, 240))
    return ImageDraw.Draw(img), Pen(STYLES["caveat"]).f("reg", "val")


_LONG = ("Quick brown birds hop along snowy fence lines and peck at crumbs "
         "beneath the winter hedgerows while the frost cracks across "
         "the garden stones")  # 141 chars; 3 lines at 1200 px
_SHORT = ("Quick brown birds hop snowy fences and peck under winter "
          "hedgerows")          # 65 chars; 1 line at 1200 px


def test_reword_passthrough_when_it_fits(monkeypatch):
    monkeypatch.setenv("PLATE_REWORD_OFFLINE", "1")  # instant fail on misuse
    d, ft = _d_ft()
    text, st = reword.fit_text("Short enough line", label="T", d=d, ft=ft,
                               max_w=380, max_lines=2, style="caveat")
    assert st == "as-written" and text == "Short enough line"


def test_reword_model_roundtrip_then_cache(monkeypatch, tmp_path):
    d, ft = _d_ft()
    calls = [0]

    def fake(prompt: str) -> str:
        calls[0] += 1
        return '{"text": "%s"}' % _SHORT

    monkeypatch.setattr(reword, "_llm", fake)
    monkeypatch.setattr(reword, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(reword, "LOG_DIR", tmp_path / "logs")
    kw = dict(label="H", d=d, ft=ft, max_w=1200, max_lines=1,
              style="caveat", face_pt=48)
    t1, st1 = reword.fit_text(_LONG, **kw)
    assert calls[0] == 1 and st1.startswith("model:")
    assert t1 == _SHORT and "\u2026" not in t1 and "..." not in t1
    t2, st2 = reword.fit_text(_LONG, **kw)
    assert calls[0] == 1 and st2.startswith("cache:") and t2 == t1


def test_reword_rejects_ellipsis_then_fails_loud(monkeypatch, tmp_path):
    d, ft = _d_ft()
    calls = [0]

    def fake(prompt: str) -> str:
        calls[0] += 1
        return '{"text": "Quick birds hop\u2026"}'

    monkeypatch.setattr(reword, "_llm", fake)
    monkeypatch.setattr(reword, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(reword, "LOG_DIR", tmp_path / "logs")
    with pytest.raises(reword.RewordError):
        reword.fit_text(_LONG, label="H", d=d, ft=ft, max_w=1200,
                        max_lines=1, style="caveat")
    assert calls[0] == 2  # one retry, then loud failure


_NUM_ORIG = ("Wingspan 7.5\u20138.5 in spans the seasonal extremes of "
             "northern flocks near the cold-water reservoir shoreline all "
             "winter")  # 2 lines at 1200 px
_NUM_DROP = "Northern flocks fly wide over the cold-water reservoir"


def test_reword_rejects_number_dropping(monkeypatch, tmp_path):
    d, ft = _d_ft()
    calls = [0]

    def fake(prompt: str) -> str:
        calls[0] += 1
        return '{"text": "%s"}' % _NUM_DROP

    monkeypatch.setattr(reword, "_llm", fake)
    monkeypatch.setattr(reword, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(reword, "LOG_DIR", tmp_path / "logs")
    with pytest.raises(reword.RewordError):
        reword.fit_text(_NUM_ORIG, label="Wingspan", d=d, ft=ft,
                        max_w=1200, max_lines=1, style="caveat")
    assert calls[0] == 2
