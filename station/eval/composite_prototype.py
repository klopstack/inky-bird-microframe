#!/usr/bin/env python3
"""CLI for the plate compositor (wave 5 grammar; logic lives in plate/).

Invocation compatibility with the wave-4 prototype is preserved:
positional TAGs name the source illustration artifact; --wing/--head
default to the t12 studies when present (pass '' to disable).

Examples:
  python3 composite_prototype.py --style caveat --alpha 0 --flow
  python3 composite_prototype.py --style kalam --alpha 0.85 t4-u1-plate-fast8
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from plate import compose  # noqa: E402
from plate.constants import STYLE_CHOICES  # noqa: E402


def _auto(default_name: str) -> Path | None:
    p = HERE / "artifacts" / default_name
    return p if p.exists() else None


def _resolve(flag: str, default_name: str) -> Path | None:
    if flag == "auto":
        return _auto(default_name)
    if flag in ("", "off", "none"):
        return None
    return Path(flag)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="plate compositor CLI")
    ap.add_argument("--style", choices=STYLE_CHOICES, default="caveat")
    ap.add_argument("--alpha", type=float, default=0.82,
                    help="veil opacity for retrofit (1.0 opaque; 0 = none)")
    ap.add_argument("--feather", type=int, default=12,
                    help="veil edge feather in px (0 = hard edge)")
    ap.add_argument("--flow", action="store_true",
                    help="flow text around the illustration's dark ink")
    ap.add_argument("--wing", default="auto",
                    help="wing-study image: path | 'auto' | ''")
    ap.add_argument("--head", default="auto",
                    help="head-study image: path | 'auto' | ''")
    ap.add_argument("tags", nargs="*", default=["t11-u1-illustration"])
    args = ap.parse_args()

    wing = _resolve(args.wing, "t12-wing-study.png")
    head = _resolve(args.head, "t12-head-study.png")

    from fixtures import profile, species  # noqa: E402
    prof, sp = profile(), species()
    for tag in args.tags:
        src = HERE / "artifacts" / f"{tag}.png"
        out = (HERE / "artifacts" / f"proto-{tag}-{args.style}"
               f"-a{int(args.alpha * 100)}"
               f"{'-flow' if args.flow else ''}.png")
        compose(src, prof, sp, out, args.style, args.alpha, args.feather,
                args.flow, wing, head)
