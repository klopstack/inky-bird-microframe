"""Shared fixtures for the local-stack plate evaluation (Downy Woodpecker pilot).

Sources, all cited by file on disk:
- taxon: artifacts/downywoodpecker-taxon.json (iNaturalist taxon 792988 name/id;
  Wikipedia REST summary for the descriptive text)
- references: references/manifest.json (iNaturalist observations, CC-licensed)
- profile: artifacts/profile-low.json (produced by run_profile_local.py, validated by
  the upstream parse_species_profile)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "reference" / "inky-bird-frame" / "src"
EVAL = Path(__file__).resolve().parent
sys.path.insert(0, str(SRC))

import tomllib  # noqa: E402

from inky_bird_frame.birds import BirdSpecies, TaxonContext  # noqa: E402
from inky_bird_frame.models import ReferencePhoto  # noqa: E402

_ALLOWLIST_PATH = ROOT / "reference" / "inky-bird-frame" / "config.example.toml"
ALLOWED_DOMAINS = tuple(
    tomllib.load(_ALLOWLIST_PATH.open("rb"))["research"]["allowed_domains"])


def species() -> BirdSpecies:
    ctx = json.loads((EVAL / "artifacts/downywoodpecker-taxon.json").read_text())
    return BirdSpecies(
        taxon_id=ctx["id"],
        common_name=ctx["preferred_common_name"],
        scientific_name=ctx["scientific_name"],
        observation_count=1,
        source="eval-fixture",
    )


def context() -> TaxonContext:
    ctx = json.loads((EVAL / "artifacts/downywoodpecker-taxon.json").read_text())
    return TaxonContext(
        taxon_id=ctx["id"],
        common_name=ctx["preferred_common_name"],
        scientific_name=ctx["scientific_name"],
        family=ctx["family"],
        summary=ctx["description"],
        source_url="https://en.wikipedia.org/wiki/Dryobates_pubescens",
    )


def references() -> list[ReferencePhoto]:
    refs = []
    for r in json.loads((EVAL / "references/manifest.json").read_text()):
        refs.append(ReferencePhoto(
            photo_id=int(r.get("photo_id") or r["observation"]),
            observation_id=int(r["observation"]),
            observer=r.get("observer") or "iNaturalist observer",
            attribution=(f"iNaturalist observation {r['observation']} "
                         f"({r.get('observer') or 'unknown'}), {r['license']}"),
            license_code=r["license"],
            source_url=f"https://www.inaturalist.org/observations/{r['observation']}",
            image_url=r.get("url") or f"(local file {r['file']})",
            width=0,
            height=0,
            filename=r["file"],
            sha256=r["sha256"],
        ))
    return refs


def profile() -> dict:
    """Parsed+validated profile (run_profile_local.py, tagged 'low')."""
    return json.loads((EVAL / "artifacts/profile-low.json").read_text())
