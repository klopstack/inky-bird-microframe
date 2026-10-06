#!/usr/bin/env python3
"""Wave 3: (a) fair infographic comparison at 50 steps, (b) AUTONOMOUS
correction loop demo through the vendored seam —
    review(t7) -> correction_findings -> edit(t7, findings) = t9 -> review(t9)
Measures review-score convergence across a bounded correction attempt using
only the real LocalStackBackend methods (no hand-written prompts: the edit
instruction IS the reviewer's own findings, as IBF's loop composes it).
Sequential (image jobs share one VRAM slot); reviews run on chat cards.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "controller" / "src"))
sys.path.insert(0, str(HERE))
import inky_bird_frame  # noqa: E402  (bind to vendored tree)
assert "controller/src" in str(inky_bird_frame.__path__[0])

from fixtures import ALLOWED_DOMAINS, profile, references, species  # noqa: E402
from inky_bird_frame.backends import LocalStackBackend  # noqa: E402

ART = HERE / "artifacts"
BASE_URL = "http://192.168.3.96:8080/v1"

results: dict[str, object] = {}


def scoreboard(tag: str) -> dict:
    parsed = json.loads((ART / f"review-{tag}-parsed.json").read_text())
    return {
        "passed": parsed["passed"],
        "species": parsed["species_accuracy"],
        "anatomy": parsed["anatomy_accuracy"],
        "text": parsed["text_accuracy"],
        "composition": parsed["composition_quality"],
        "location_free": parsed["location_free"],
        "corrections": len(parsed["correction_findings"]),
    }


def make(**kw) -> LocalStackBackend:
    return LocalStackBackend(BASE_URL, "sk-noop", "Qwen3.8", "sensenova-u1",
                             effort="low", **kw)


def review(tag: str, plate: Path, *, backend: LocalStackBackend) -> None:
    t0 = time.time()
    backend.review_plate(
        species(), profile(), references(), plate,
        [HERE / r.filename for r in references()],
        ART / f"review-{tag}-raw.json",
        ART / f"review-{tag}.log",
        allowed_domains=ALLOWED_DOMAINS,
    )
    # Re-parse offline-style (the backend already wrote the raw file and
    # raised nothing; derive the scoreboard for logging).
    from inky_bird_frame.codex_runner import _parse_review
    review_obj = _parse_review(
        json.loads((ART / f"review-{tag}-raw.json").read_text()),
        profile(), ALLOWED_DOMAINS)
    sb = {
        "passed": review_obj.passed,
        "species": review_obj.species_accuracy,
        "anatomy": review_obj.anatomy_accuracy,
        "text": review_obj.text_accuracy,
        "composition": review_obj.composition_quality,
        "location_free": review_obj.location_free,
        "corrections": len(review_obj.correction_findings),
    }
    (ART / f"review-{tag}-parsed.json").write_text(json.dumps({
        "passed": review_obj.passed,
        "location_free": review_obj.location_free,
        "species_accuracy": review_obj.species_accuracy,
        "anatomy_accuracy": review_obj.anatomy_accuracy,
        "text_accuracy": review_obj.text_accuracy,
        "composition_quality": review_obj.composition_quality,
        "findings": list(review_obj.findings),
        "correction_findings": list(review_obj.correction_findings),
        "verification_sources": [dict(s) for s in review_obj.verification_sources],
        "profile_conflicts": [dict(c) for c in review_obj.profile_conflicts],
    }, indent=1, ensure_ascii=False))
    print(f"review {tag}: {sb} ({time.time()-t0:.0f}s)", flush=True)
    results[f"review_{tag}"] = sb


def main() -> None:
    # (a) infographic at 50 steps — the fair comparison.
    try:
        t0 = time.time()
        make(chat_model="Qwen3.8", image_model="sensenova-infographic",
             image_steps=50).generate_plate(
                species(), profile(), references(), [],
                ART / "t8-infographic-plate-50.png",
                ART / "t8-gen.log",
            )
        print(f"t8: OK ({time.time()-t0:.0f}s)", flush=True)
        results["t8"] = "ok"
    except Exception as e:
        print(f"t8: FAILED ({time.time()-t0:.0f}s): {e!r:.300}", flush=True)
        results["t8"] = repr(e)

    # (b) autonomous loop on t7.
    t7 = ART / "t7-u1-plate-corrected.png"
    review("t7", t7, backend=make())
    t7_sb = results.get("review_t7", {})
    if t7_sb.get("passed"):
        print("t7 already passes — no correction attempt needed.", flush=True)
        (ART / "loop-demo.json").write_text(json.dumps(results, indent=1))
        return
    t0 = time.time()
    editable = make(edit_capable=True, image_steps=50)
    editable.generate_plate(
        species(), profile(), references(), [],
        ART / "t9-u1-plate-corrected2.png",
        ART / "t9-gen.log",
        # The reviewer's OWN findings, verbatim — exactly how IBF composes
        # a correction attempt.
        correction_findings=tuple(json.loads(
            (ART / "review-t7-parsed.json").read_text())["correction_findings"]),
        correction_source_path=t7,
    )
    print(f"t9 (edit from t7 review findings): OK ({time.time()-t0:.0f}s)", flush=True)
    review("t9", ART / "t9-u1-plate-corrected2.png", backend=editable)
    (ART / "loop-demo.json").write_text(json.dumps(results, indent=1))
    print("LOOP DEMO COMPLETE:", flush=True)
    print(json.dumps({k: results.get(k) for k in
                      ("t8", "review_t7", "review_t9")}, indent=1), flush=True)


if __name__ == "__main__":
    main()
