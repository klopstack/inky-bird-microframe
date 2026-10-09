"""Canvas geometry, colours, font tables, swatch lexicon. Data only —
no logic, no species content. Downy's numbers live in the profile JSON
and the test fixtures (D-024)."""
from __future__ import annotations

from pathlib import Path

FD = Path(__file__).resolve().parents[1] / "fonts"
CAVEAT = FD / "Caveat-Variable.ttf"
KALAM_R = FD / "Kalam-Regular.ttf"
KALAM_B = FD / "Kalam-Bold.ttf"
SERIF = "/usr/share/fonts/liberation-serif-fonts/LiberationSerif-Regular.ttf"
SERIF_I = "/usr/share/fonts/liberation-serif-fonts/LiberationSerif-Italic.ttf"
SERIF_B = "/usr/share/fonts/liberation-serif-fonts/LiberationSerif-Bold.ttf"

W, H = 1760, 2368
INK = (30, 28, 24)
INK_SOFT = (92, 86, 72)
CREAM_INK = (243, 236, 216)   # inverted lettering over dark plumage
PAPER_BASE = (250, 247, 240)  # deterministic ground for RGBA heroes

# ---- zone geometry (absolute px; fraction in the comment) ------------------
# Wave-5.2 grammar (owner revision 2026-10-06): title centered on the PAGE;
# Behaviour flows top-right (left of the scale, under the title, around the
# image); studies are large (~66% of page width combined), SILHOUETTE-cut
# so they blend in; palette stamps are label-free, 2-3 rows UNDER the gauge.
TITLE_MID = 0.5 * W                              # title centred on the page
COL_X0, COL_X1 = 0.025 * W, 0.410 * W            # left text column
COL_Y0, COL_Y1 = 0.140 * H, 0.770 * H            # (floor tracks the
                                                 #  wave-5.4 reference band)
BEHAVIOR_BOX = (0.475 * W, 0.130 * H, 0.815 * W, 0.560 * H)  # top-right flow
RULE_X0 = 0.830 * W                              # scale strip starts x 0.830
# Bottom studies (wave-5.4, owner: the upstream REFERENCE PLATE is the
# scale yardstick — its studies run ~19% of page height to near the bottom
# edge, uncaptioned, detail-view sized): band y 0.780-0.984 — 5.4c pulled
# the bottom to the page edge (owner: "still a lot of space between the
# studies and the bottom of the page"). Same horizontal placements as
# wave 5.2 (owner: "placements are right"). NO captions. ~66% combined.
# wave-6.3 (2026-10-08, owner): the wing study is LANDSCAPE (fan
# ~2.06:1) - the near-square box left it floating at 56% coverage.
# Stretch the wing box toward the subject's shape; the head slides
# over (owner: "that is fine"), stopping short of the stamp grid
# (STAMP_ZONE starts 0.835W). Both studies then fill ~91% of their
# boxes; the head trades ~16% linear size for the wing gaining 1.6x.
WING_BOX = (0.026 * W, 0.780 * H, 0.540 * W, 0.984 * H)
HEAD_BOX = (0.557 * W, 0.780 * H, 0.821 * W, 0.984 * H)
# Palette stamp grid (label-free), below the gauge, 2 cols / 2-3 rows.
STAMP_ZONE = (0.835 * W, 0.818 * H, 0.985 * W, 0.975 * H)
STAMP_COLS = 2
STAMP_CHIP = 56
SCALE_X_IN, SCALE_X_CM = 0.878 * W, 0.952 * W    # dual-ruler x positions
SCALE_Y_TOP, SCALE_Y_BOT = 0.225 * H, 0.810 * H  # dual-ruler y extent

# Colour-name lexicon (generic vocabulary, not species data). Bracketed
# qualifiers are stripped before lookup ("Crimson red (males)").
PALETTE_SWATCHES: dict[str, tuple[int, int, int]] = {
    "jet black": (20, 20, 20), "black": (20, 20, 20),
    "white": (250, 248, 240), "pure white": (250, 248, 240),
    "crimson": (158, 27, 30), "crimson red": (158, 27, 30), "red": (158, 27, 30),
    "slate": (107, 112, 117), "slate grey": (107, 112, 117), "grey": (107, 112, 117),
    "brown": (122, 90, 58), "tan": (178, 148, 110),
    "blue": (63, 90, 130), "yellow": (210, 180, 70), "orange": (205, 122, 50),
    "olive": (126, 128, 84), "buff": (226, 214, 180), "pink": (196, 128, 140),
}

# Hand-lettered field-notebook lettering: sizes/leads per face. Caveat is
# narrow with a tall script x-height, so it takes the biggest point sizes.
# Inter-SECTION spacing is enforced at 1.5 line heights by
# text_panels.SECTION_GAP_LINES (owner spec 2026-10-06), on top of these.
#
# LEADS ARE METRIC-DERIVED (wave-6.5 defect fix, 2026-10-09): the old
# values (50/47/45) were TUNED BELOW EACH FACE'S FULL LINE HEIGHT, so
# every line's descenders reached into the next line's territory — and
# the wave-6.2 paper backing (which starts 6px above each new line) then
# scraped the line above's descenders: at 100% zoom every line except
# the last looked "faded out" (owner-reported, habitat crop). Leads must
# clear the worst consecutive-line transition, measured from the real
# font files (ascent+descent; +2px AA buffer):
#   caveat: val48->val48 = 62, head52(desc)->val48 = 63  -> 65
#   kalam : val40->val40 = 65, head42(desc)->val40 = 66  -> 68
#   serif : val40->val40 = 45, head44(desc)->val40 = 46  -> 48
# tests/test_style_leads.py guards the invariant.
STYLES: dict[str, dict] = {
    "caveat": dict(
        paths={"reg": CAVEAT, "bold": CAVEAT, "it": CAVEAT}, var=True,
        sizes=dict(title=118, sub=62, fam=44, head=52, lab=48, val=48,
                   tick=38, cap=38, dock=36),
        lead=65, gap=28),
    "kalam": dict(
        paths={"reg": KALAM_R, "bold": KALAM_B, "it": KALAM_R}, var=False,
        sizes=dict(title=104, sub=58, fam=42, head=42, lab=40, val=40,
                   tick=36, cap=36, dock=34),
        lead=68, gap=28),
    "serif": dict(
        paths={"reg": SERIF, "bold": SERIF_B, "it": SERIF_I}, var=False,
        sizes=dict(title=96, sub=54, fam=40, head=44, lab=40, val=40,
                   tick=34, cap=34, dock=32),
        lead=48, gap=30),
}

STYLE_CHOICES = sorted(STYLES)
