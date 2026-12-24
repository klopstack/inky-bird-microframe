"""Unit tests — plate.chrome: scale-bounds parsing (species-neutral),
colour lexicon, and the label-free stamp grid (wave-5.2 grammar)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

from plate.chrome import major_step, scale_bounds, stamp_grid_plan, swatch_rgb  # noqa: E402
from plate.constants import PALETTE_SWATCHES, STAMP_ZONE  # noqa: E402

PROFILE = {
    "measurements": {"length": "5.5\u20136 in (\u224814\u201315 cm)"},
    "palette": ["Jet black", "Pure white", "Crimson red (males)",
                "Slate grey (tarsal skin and feet)"],
}


def test_scale_bounds_two_units():
    assert scale_bounds(PROFILE["measurements"]["length"]) == (6, 15)


def test_scale_bounds_other_species():
    # Synthetic raptor-scale string: proves generality (no Downy constants).
    assert scale_bounds("13\u201316 in (\u224833\u201341 cm)") == (16, 45)


def test_scale_bounds_only_inches_converts():
    assert scale_bounds("14 in") == (14, 40)


def test_scale_bounds_only_cm_converts():
    assert scale_bounds("28 cm") == (12, 30)


def test_scale_bounds_big_bird_in_feet_and_metres():
    assert scale_bounds("4 ft 6 in-5 ft 5 in (1.4-1.7 m)") == (65, 170)


def test_scale_bounds_big_bird_labels_stay_apart():
    in_hi, cm_hi = scale_bounds("138-165 cm")
    assert in_hi / major_step(in_hi, 1) <= 20 and cm_hi / major_step(cm_hi, 5) <= 20


def test_scale_bounds_other_ways_of_writing():
    assert scale_bounds("5 1/2-6 1/2 in") == (7, 20)
    assert scale_bounds("130-150 mm") == (6, 15)
    assert scale_bounds("15 centimeters") == (6, 15)


def test_scale_bounds_rejects_prose():
    with pytest.raises(ValueError):
        scale_bounds("about six inches long")


def test_swatch_known_lookup():
    assert swatch_rgb("Crimson red", PALETTE_SWATCHES) == (158, 27, 30)


def test_swatch_case_fold():
    assert swatch_rgb("Jet Black", PALETTE_SWATCHES) == (20, 20, 20)


def test_swatch_unknown_falls_back_neutral(capsys):
    assert swatch_rgb("teal iridescence", PALETTE_SWATCHES) == (136, 136, 136)
    assert "warning" in capsys.readouterr().out


def test_stamp_grid_four_colors_two_by_two():
    plan = stamp_grid_plan(PROFILE)
    assert [it["name"] for it in plan] == ["Jet black", "Pure white",
                                           "Crimson red", "Slate grey"]
    assert all(it["rgb"] != (136, 136, 136) for it in plan)
    xs = sorted({round(it["cx"]) for it in plan})
    ys = sorted({round(it["cy"]) for it in plan})
    assert len(xs) == 2 and len(ys) == 2  # 2 cols x 2 rows
    zx0, zy0, zx1, zy1 = STAMP_ZONE
    for it in plan:
        assert zx0 < it["cx"] < zx1 and zy0 < it["cy"] < zy1
    assert stamp_grid_plan(PROFILE) == plan  # deterministic


def test_stamp_grid_five_colors_make_third_row():
    prof = dict(PROFILE, palette=["Jet black", "White", "Crimson red",
                                  "Blue", "Brown"])
    ys = sorted({round(it["cy"]) for it in stamp_grid_plan(prof)})
    assert len(ys) == 3


def test_stamp_grid_seven_colors_is_a_data_error():
    seven = ["Jet black", "White", "Crimson red", "Blue",
             "Brown", "Olive", "Pink"]
    with pytest.raises(ValueError):
        stamp_grid_plan(dict(PROFILE, palette=seven))
