#!/usr/bin/env python3
"""Wave 2, path A: the REAL IBF profile_prompt through Qwen3.8 on the local stack,
validated by the REAL IBF parse_species_profile (byte-identical validators).

Usage: python3 run_profile_local.py [--thinking on|off] [--tag TAG]
Saves raw content + parsed profile under artifacts/.

Adaptation note (vs codex path): CodexRunner obtains structured JSON via the codex CLI's
`--output-schema` file (codex_runner.py L213). Plain chat completions return free text,
so this evaluator adds a tolerant JSON extractor (strip fences, first balance-complete
object). The validator itself is imported unchanged from the reference tree.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "reference" / "inky-bird-frame" / "src"
sys.path.insert(0, str(SRC))

BASE_URL = "http://192.168.3.96:8080/v1"
CHAT_MODEL = "Qwen3.8"

from inky_bird_frame.birds import BirdSpecies, TaxonContext  # noqa: E402
from inky_bird_frame.codex_runner import PROFILE_SCHEMA, parse_species_profile  # noqa: E402
from inky_bird_frame.models import ReferencePhoto  # noqa: E402
from inky_bird_frame.prompts import PROMPT_VERSION, profile_prompt  # noqa: E402

import tomllib  # noqa: E402

_ALLOWLIST_PATH = ROOT / "reference" / "inky-bird-frame" / "config.example.toml"
ALLOWED_DOMAINS = tuple(
    tomllib.load(_ALLOWLIST_PATH.open("rb"))["research"]["allowed_domains"])
assert "nationalzoo.si.edu" in ALLOWED_DOMAINS


def load_fixture() -> tuple[BirdSpecies, TaxonContext, list[ReferencePhoto]]:
    ctx = json.loads(Path(__file__).parent.joinpath("artifacts/downywoodpecker-taxon.json").read_text())
    refs_manifest = json.loads(Path(__file__).parent.joinpath("references/manifest.json").read_text())
    species = BirdSpecies(
        taxon_id=ctx["id"],
        common_name=ctx["preferred_common_name"],
        scientific_name=ctx["scientific_name"],
        observation_count=1,
        source="eval-fixture",
    )
    context = TaxonContext(
        taxon_id=ctx["id"],
        common_name=ctx["preferred_common_name"],
        scientific_name=ctx["scientific_name"],
        family=ctx["family"],
        summary=ctx["description"],
        source_url="https://en.wikipedia.org/wiki/Dryobates_pubescens",
    )
    refs = []
    for r in refs_manifest:
        refs.append(ReferencePhoto(
            photo_id=int(r.get("photo_id") or r["observation"]),
            observation_id=int(r["observation"]),
            observer=r.get("observer") or "iNaturalist observer",
            attribution=f"iNaturalist observation {r['observation']} ({r.get('observer') or 'unknown'}), {r['license']}",
            license_code=r["license"],
            source_url=f"https://www.inaturalist.org/observations/{r['observation']}",
            image_url=r.get("url") or f"(local file {r['file']})",
            width=0,
            height=0,
            filename=r["file"],
            sha256=r["sha256"],
        ))
    return species, context, refs


def extract_json(text: str) -> dict:
    """Tolerant extractor for chat-completion bodies (see module docstring)."""
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*", "", t)
    t = re.sub(r"\s*```$", "", t)
    start = t.find("{")
    if start < 0:
        raise ValueError(f"no JSON object in model output (first 300 chars): {text[:300]!r}")
    dec = json.JSONDecoder()
    obj, _end = dec.raw_decode(t[start:])
    return obj


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--thinking", choices=("on", "off", "low"), default="off")
    ap.add_argument("--schema", action="store_true",
                    help="attach response_format json_schema (upstream PROFILE_SCHEMA)")
    ap.add_argument("--tag", default="")
    args = ap.parse_args()
    effort = args.thinking

    species, context, refs = load_fixture()
    prompt = profile_prompt(species, context, refs, ALLOWED_DOMAINS)
    print(f"prompt: {len(prompt)} chars | PROMPT_VERSION={PROMPT_VERSION}")

    payload: dict = {
        "model": CHAT_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 16000,
    }
    if effort == "off":
        payload["chat_template_kwargs"] = {"enable_thinking": False}
    elif effort == "low":
        payload["reasoning_effort"] = "low"
    if args.schema:
        payload["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": "species_profile", "schema": PROFILE_SCHEMA},
        }

    req = urllib.request.Request(
        f"{BASE_URL}/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "Authorization": "Bearer sk-noop"},
    )
    t0 = time.time()
    try:
        resp = json.load(urllib.request.urlopen(req, timeout=1800))
    except urllib.error.HTTPError as e:
        print(f"SERVER REJECTED PAYLOAD (HTTP {e.code}): {e.read().decode(errors='replace')[:400]}")
        sys.exit(3)
    dur = time.time() - t0
    msg = resp["choices"][0]["message"]
    content = msg.get("content") or ""
    reasoning_tok = ((resp.get("usage") or {}).get("completion_tokens_details") or {}).get("reasoning_tokens", 0)
    print(f"chat: {dur:.1f}s finish={resp['choices'][0].get('finish_reason')} "
          f"reasoning_tok={reasoning_tok} content_chars={len(content)}")

    suffix = args.tag or {"on": "think", "off": "nothink", "low": "low"}[effort]
    arts = Path(__file__).parent / "artifacts"
    (arts / f"profile-{suffix}-raw.txt").write_text(content)
    (arts / f"profile-{suffix}-meta.json").write_text(json.dumps({
        "model": CHAT_MODEL, "thinking": effort, "elapsed_s": round(dur, 1),
        "reasoning_tokens": reasoning_tok, "finish_reason": resp["choices"][0].get("finish_reason"),
        "prompt_version": PROMPT_VERSION,
    }, indent=1))

    try:
        obj = extract_json(content)
    except ValueError as e:
        print(f"EXTRACT FAIL: {e}")
        sys.exit(2)
    try:
        profile = parse_species_profile(obj, ALLOWED_DOMAINS)
    except Exception as e:  # GenerationError family
        print(f"VALIDATE FAIL ({type(e).__name__}): {e}")
        sys.exit(1)
    out = arts / f"profile-{suffix}.json"
    out.write_text(json.dumps(profile, indent=2, ensure_ascii=False))
    print(f"VALIDATE OK -> {out.relative_to(ROOT)}")
    print("  field_marks:", len(profile["field_marks"]), "| palette:", len(profile["palette"]))
    for s in profile["sources"]:
        print("  source:", s.get("domain"), s.get("url", "")[:70])


if __name__ == "__main__":
    main()
