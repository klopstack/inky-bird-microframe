#!/usr/bin/env python3
"""Draw one composited plate for any species: references + profile + art.

  ../controller/.venv/bin/python run_species_plate.py 9176 \\
      "White-crowned Sparrow" "Zonotrichia leucophrys"

Uses the station's config.toml with every path moved to work/. Photos and the
profile come from the controller's own code; work/<taxon>/ gets profile.json,
brief.json, head/wing/hero.png and plate.png. Existing files are reused, so
deleting one redraws just that part."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE / "work"
sys.path.insert(0, str(HERE.parent / "controller" / "src"))

from inky_bird_frame.backends import make_generation_runner  # noqa: E402
from inky_bird_frame.birds import BirdSpecies  # noqa: E402
from inky_bird_frame.config import load_config  # noqa: E402
from inky_bird_frame.controller import (load_or_create_profile,  # noqa: E402
                                        load_or_fetch_references)

T0 = time.time()


def say(*a) -> None:
    print(f"[{time.time() - T0:5.0f}s]", *a, flush=True)


def station_config():
    text = (HERE.parent / "deploy" / "config.toml").read_text()
    for name in ("workspace", "catalog", "var/controller", "var/display-node"):
        text = text.replace(f'= "{name}"', f'= "{WORK / name}"')
    path = WORK / "config.toml"
    path.write_text(text)
    return load_config(path)


def main() -> None:
    taxon, common, scientific = int(sys.argv[1]), sys.argv[2], sys.argv[3]
    out = WORK / str(taxon)
    out.mkdir(parents=True, exist_ok=True)
    (WORK / "catalog" / "species").mkdir(parents=True, exist_ok=True)
    (WORK / "workspace").mkdir(exist_ok=True)
    config = station_config()
    species = BirdSpecies(taxon_id=taxon, common_name=common, scientific_name=scientific,
                          observation_count=1, source="BirdNET-Go")
    refs = load_or_fetch_references(config, species)
    paths = [config.controller.state_dir / "references" / str(taxon) / r.filename for r in refs]
    runner = make_generation_runner(config, config.controller.workspace_dir)
    if not (out / "profile.json").exists():
        load_or_create_profile(config, species, refs, paths, runner,
                               out / "profile.json", out / "profile.log")
        say("profile written")
    profile = json.loads((out / "profile.json").read_text())
    image = runner.compose_plate(species, profile, paths, out, out / "plate.log")
    image.save(out / "plate.png")
    say("plate written")


if __name__ == "__main__":
    main()
