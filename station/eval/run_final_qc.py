#!/usr/bin/env python3
"""Finalist QC sweep — one command, zero eye-balling (phase-2 finale).

Runs the whole automation stack over every candidate for the final plate:
  ground_flat     studies only (heroes run the paper contract, unscored)
  border_ink      gated for studies, descriptive for heroes
  artifact_probe  vision: spurious text + rule-straight artifacts

Candidates (missing files skipped gracefully — run any time after the
fix wave, even before it lands):
  heroes  t13-hero-a.png  t13-hero-b.png        (paper, owner pick)
  wings   t13-wing-a2.png (corrected)  t13-wing-b.png (backup)
  heads   t13-head-b2.png (reconditioned) t13-head-b.png (backup)
  t13-wing-a.png kept in the sweep for the record (known flags).

Prints one JSON line per asset summarising all checks, then a SUMMARY.
Exit 0 iff every PRESENT study passes all gated checks (heroes count
probe only).
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
ART = HERE / "artifacts"

from ground_check import ground_flat  # noqa: E402
from qc_checks import artifact_probe, border_ink  # noqa: E402

CANDIDATES = [
    ("t13-hero-a.png", "hero"),
    ("t13-hero-b.png", "hero"),
    ("t13-wing-a.png", "study"),
    ("t13-wing-a2.png", "study"),
    ("t13-wing-b.png", "study"),
    ("t13-head-b.png", "study"),
    ("t13-head-b2.png", "study"),
]


def main() -> int:
    t0 = time.time()
    all_ok = True
    for name, cls in CANDIDATES:
        p = ART / name
        if not p.exists():
            print(json.dumps({"asset": name, "class": cls, "status":
                              "SKIPPED (not present yet)"}))
            continue
        rec = {"asset": name, "class": cls}
        try:
            if cls == "study":
                rec["ground"] = ground_flat(p)
                rec["border"] = border_ink(p, gate=True)
            else:
                rec["ground"] = {"note": "unscored (paper contract)"}
                rec["border"] = border_ink(p, gate=False)
            rec["probe"] = artifact_probe(p)
        except Exception as e:  # noqa: BLE001
            rec["error"] = repr(e)[:300]
            rec["passed"] = False
        else:
            probe_ok = rec["probe"].get("passed") is True
            rec["passed"] = (probe_ok
                             if cls == "hero"
                             else (rec["ground"]["passed"]
                                   and rec["border"]["passed"]
                                   and probe_ok))
            all_ok &= rec["passed"]
        print(json.dumps(rec, ensure_ascii=False))
    print(f"SUMMARY {'ALL GREEN' if all_ok else 'FLAG(S)'} in "
          f"{(time.time() - t0) / 60:.1f} min")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
