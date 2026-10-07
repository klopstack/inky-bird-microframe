#!/usr/bin/env python3
"""Build the FINAL t13 plate with the FROZEN compositor (wave 5.4f).

Frozen configuration (golden reference,
tests/test_plate_e2e.py::test_compose_double_run_byte_identical):
    style="caveat"  alpha=0.0  feather=0  flow=True
alpha 0.0 is MANDATORY for paper heroes: the hero's paper ground IS the
page substrate (D-028 rider 3) — any wipe veil would flatten the very
texture the owner signed off. Studies inherit the hero's exact paper via
bg_color sampling, so they cut in seamlessly.

Usage:
    python3 build_final_plate.py --wing WING.png --head HEAD.png \
        [--hero HEROPNG] [--out OUT.png]
then the real gate:
    python3 run_review_local.py OUT.png --tag final
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
# Same binding order as run_review_local (empirically working): bind the
# vendored inky_bird_frame to controller/src BEFORE fixtures, which would
# otherwise let the pristine reference tree win the package lookup.
sys.path.insert(0, str(HERE.parent / "controller" / "src"))
sys.path.insert(0, str(HERE))
import inky_bird_frame  # noqa: E402,F401

assert "controller/src" in str(inky_bird_frame.__path__[0])

from fixtures import profile, species  # noqa: E402
from plate import compose  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--wing", type=Path, required=True)
    ap.add_argument("--head", type=Path, required=True)
    ap.add_argument("--hero", type=Path,
                    default=HERE / "artifacts" / "t13-hero-b.png")
    ap.add_argument("--out", type=Path,
                    default=HERE / "artifacts" / "plate-t13-final.png")
    a = ap.parse_args()
    for p in (a.wing, a.head, a.hero):
        if not p.exists():
            raise SystemExit(f"missing input: {p}")
    compose(a.hero, profile(), species(), a.out, "caveat",
            alpha=0.0, feather=0, flow=True,
            wing=a.wing, head=a.head)


if __name__ == "__main__":
    main()
