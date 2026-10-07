#!/usr/bin/env python3
"""Wave 2c: the REAL LocalStackBackend.review_plate (vendored seam code, real
transport) judging a real generated plate — validates the vision review pass
end-to-end, including the REVIEW_SCHEMA round-trip and _parse_review gate.

Usage: python3 run_review_local.py <plate.png> [--tag TAG]
Saves the raw review + parsed fields under artifacts/.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
# Bind the inky_bird_frame package to the VENDORED seam tree first:
# fixtures.py later inserts the pristine reference src at path head, which
# would win any package not yet imported (the reference tree has no
# backends.py).
sys.path.insert(0, str(HERE.parent / "controller" / "src"))
sys.path.insert(0, str(HERE))
import inky_bird_frame  # noqa: E402,F401  (binds the package location)

assert "controller/src" in str(inky_bird_frame.__path__[0]), inky_bird_frame.__path__

from fixtures import ALLOWED_DOMAINS, profile, references, species  # noqa: E402

from inky_bird_frame.backends import LocalStackBackend  # noqa: E402

BASE_URL = "http://192.168.3.96:8080/v1"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("plate", type=Path)
    ap.add_argument("--tag", default="")
    args = ap.parse_args()
    tag = args.tag or args.plate.stem

    backend = LocalStackBackend(
        BASE_URL, "sk-noop", "Qwen3.8", "sensenova-u1", effort="low")

    refs = references()
    reference_paths = [HERE / r.filename for r in refs]
    review = backend.review_plate(
        species(),
        profile(),
        refs,
        args.plate,
        reference_paths,
        HERE / "artifacts" / f"review-{tag}-raw.json",
        HERE / "artifacts" / f"review-{tag}.log",
        allowed_domains=ALLOWED_DOMAINS,
    )
    out = {
        "passed": review.passed,
        "location_free": review.location_free,
        "species_accuracy": review.species_accuracy,
        "anatomy_accuracy": review.anatomy_accuracy,
        "text_accuracy": review.text_accuracy,
        "composition_quality": review.composition_quality,
        "findings": list(review.findings),
        "correction_findings": list(review.correction_findings),
        "resolved_corrections": list(review.resolved_corrections),
        "verification_sources": [
            ({"title": s["title"], "url": s["url"]} if isinstance(s, dict)
             else {"title": s.title, "url": s.url})
            for s in review.verification_sources
        ],
        "profile_conflicts": [
            {k: v for k, v in c.items()} for c in review.profile_conflicts
        ],
    }
    (HERE / "artifacts" / f"review-{tag}-parsed.json").write_text(
        json.dumps(out, indent=1, ensure_ascii=False))
    print(json.dumps({k: out[k] for k in (
        "passed", "location_free", "species_accuracy", "anatomy_accuracy",
        "text_accuracy", "composition_quality")}, indent=1))
    print(f"findings: {len(out['findings'])} | correction_findings: {len(out['correction_findings'])}")
    for f in out["correction_findings"][:12]:
        print("  -", f[:160])
    if out["findings"]:
        for f in out["findings"][:6]:
            print("  note:", f[:160])
    if out["profile_conflicts"]:
        print("  profile_conflicts:", out["profile_conflicts"])


if __name__ == "__main__":
    main()
