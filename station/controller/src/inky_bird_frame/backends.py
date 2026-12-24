"""Patch ② (D-023) — owned AI-backend seam for the generation pipeline.

Upstream inky-bird-frame (@ 15eefcc2, see PROVENANCE.md) talks to exactly one
backend: the Codex CLI subprocess, constructed once in ``controller.py``
(``generate_candidate``) and driven through three methods:

- ``create_profile``  -> prompts.profile_prompt + PROFILE_SCHEMA, parsed by
  ``codex_runner.parse_species_profile`` and guarded for taxon identity
  (codex_runner.py L248-253)
- ``generate_plate``  -> prompts.plate_prompt, model writes the bitmap,
  non-empty file post-condition (codex_runner.py L289-290)
- ``review_plate``    -> prompts.review_prompt + REVIEW_SCHEMA, parsed by
  ``codex_runner._parse_review``

This module introduces the ``GenerationRunner`` interface those three methods
define, keeps the Codex path byte-for-byte (``CodexBackend`` delegates to the
untouched ``CodexRunner``), and adds ``LocalStackBackend``, which speaks the
owner's local LLM stack (llama-swap, OpenAI-compatible; measured capability
facts and open items in ``docs/DECISIONS.md`` D-023).

Faithfulness rules for ``LocalStackBackend`` (D-022):
- All validation is delegated to the upstream parsers imported above; nothing
  is re-implemented, only transported differently.
- Artifacts and logs mirror the Codex contract: raw JSON at ``output_path``
  (profile/review), the bitmap at the plate ``output_path``, and a readable
  run log at ``log_path``.
- Transport adaptations are the only deviations and are named:
  * structured JSON arrives as chat content, so a tolerant JSON extractor
    stands in for Codex's ``--output-schema`` file (codex_runner.py L213);
    schema confinement is restored with ``response_format`` json_schema
    (measured honoured by the serving stack, 2026-10-06, station/eval);
  * the plate prompt's trailing delivery procedures (Codex workspace file
    ops) are stripped because the API call itself delivers the bitmap
    (measured in station/eval prompt staging, 2026-10-06);
  * correction attempts use the stack's image EDIT channel, mirroring the
    Codex path's correction-source image ordering (codex_runner.py L271-274).
"""
from __future__ import annotations

import base64
import http.client
import json
import re
import socket
import urllib.error
import urllib.request
import uuid
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Protocol, cast

from .birds import BirdSpecies, TaxonContext
from .codex_runner import (
    CodexRunner,
    PROFILE_SCHEMA,
    REVIEW_SCHEMA,
    GenerationError,
    _parse_review,
    parse_species_profile,
)
from .models import (
    ProfileConflict,
    QualityReview,
    ReferencePhoto,
    SpeciesProfileData,
)
from .plate.chrome import scale_bounds
from .plate.measure import tidy_range
from .prompts import profile_prompt, plate_prompt, review_prompt
from .sources import (
    EVIDENCE_SCHEMA,
    PageFetcher,
    evidence_prompt,
    fetch_species_pages,
    review_sources_prompt,
    source_prompt,
    unsupported_measurements,
    unsupported_statements,
)

if TYPE_CHECKING:
    from PIL import Image

Transport = Callable[[str, str, bytes, dict[str, str], int], tuple[int, bytes]]


def _default_transport(
    method: str, url: str, body: bytes, headers: dict[str, str], timeout_seconds: int
) -> tuple[int, bytes]:
    request = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()
    except (socket.timeout, TimeoutError) as exc:
        raise GenerationError(
            f"Local stack request timed out after {timeout_seconds} seconds"
        ) from exc
    except (urllib.error.URLError, OSError, http.client.HTTPException) as exc:
        raise GenerationError(f"Local stack request failed: {exc!r}") from exc


def _extract_json_object(content: str) -> object:
    """Tolerant stand-in for Codex's --output-schema file (codex_runner.py L213)."""
    text = content.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    if start < 0:
        raise GenerationError(
            f"Local stack returned no JSON object (first 200 chars: {content[:200]!r})"
        )
    try:
        object_, _end = json.JSONDecoder().raw_decode(text[start:])
    except json.JSONDecodeError as exc:
        raise GenerationError(f"Local stack returned malformed JSON: {exc}") from exc
    return object_


_PLATE_DELIVERY_MARKERS = (
    "\n\nGenerate exactly one image using the",
    "\n\nGenerate the image using the built-in image generation tool.",
)


def _strip_plate_delivery_procedures(prompt: str) -> str:
    """Remove the Codex-workspace file-op tail; the API call delivers the bitmap."""
    cut = min(
        (prompt.index(marker) for marker in _PLATE_DELIVERY_MARKERS if marker in prompt),
        default=len(prompt),
    )
    return prompt[:cut].rstrip() + "\n"


def _image_mime(data: bytes) -> str:
    if data.startswith(b"\x89PNG"):
        return "image/png"
    if data.startswith(b"\xff\xd8"):
        return "image/jpeg"
    return "application/octet-stream"


def _image_data_url(image: Path | bytes) -> str:
    data = image if isinstance(image, bytes) else image.read_bytes()
    encoded = base64.b64encode(data).decode("ascii")
    return f"data:{_image_mime(data)};base64,{encoded}"


def _multipart(fields: dict[str, object], images: Sequence[Path | bytes]) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    parts: list[bytes] = []
    for name, value in fields.items():
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n'
            f"{value}\r\n".encode()
        )
    for index, image in enumerate(images):
        data = image if isinstance(image, bytes) else image.read_bytes()
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="image"; '
            f'filename="image-{index}"\r\nContent-Type: {_image_mime(data)}\r\n\r\n'.encode()
            + data
            + b"\r\n"
        )
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def guard_profile_identity(profile: SpeciesProfileData, species: BirdSpecies) -> None:
    """Same identity guard as CodexRunner.create_profile (codex_runner.py L248-253)."""
    if (
        profile["taxon_id"] != species.taxon_id
        or profile["common_name"] != species.common_name
        or profile["scientific_name"] != species.scientific_name
    ):
        raise GenerationError(
            "Codex profile identity does not match the discovered taxon"
        )


class GenerationRunner(Protocol):
    """Observable contract of the generation backend (see module docstring)."""

    generator_description: str
    requested_model: str | None

    def create_profile(
        self,
        species: BirdSpecies,
        context: TaxonContext,
        references: list[ReferencePhoto],
        reference_paths: list[Path],
        output_path: Path,
        log_path: Path,
        *,
        allowed_domains: tuple[str, ...],
        prior_profile: SpeciesProfileData | None = None,
        profile_conflicts: tuple[ProfileConflict, ...] = (),
    ) -> SpeciesProfileData: ...

    def generate_plate(
        self,
        species: BirdSpecies,
        profile: SpeciesProfileData,
        references: list[ReferencePhoto],
        reference_paths: list[Path],
        output_path: Path,
        log_path: Path,
        correction_findings: tuple[str, ...] = (),
        *,
        correction_source_path: Path | None = None,
        invariant_findings: tuple[str, ...] = (),
    ) -> Path: ...

    def review_plate(
        self,
        species: BirdSpecies,
        profile: SpeciesProfileData,
        references: list[ReferencePhoto],
        plate_path: Path,
        reference_paths: list[Path],
        output_path: Path,
        log_path: Path,
        *,
        allowed_domains: tuple[str, ...],
        prior_corrections: tuple[str, ...] = (),
        prior_profile_conflicts: tuple[ProfileConflict, ...] = (),
    ) -> QualityReview: ...


class CodexBackend:
    """Delegation wrapper keeping the upstream Codex-CLI path semantics unchanged."""

    generator_description = "Codex subscription / built-in gpt-image-2"

    def __init__(
        self,
        executable: Path,
        workspace: Path,
        timeout_seconds: int = 1200,
        *,
        model: str | None = None,
        _runner: CodexRunner | None = None,
    ) -> None:
        self.runner = _runner or CodexRunner(
            executable, workspace, timeout_seconds, model=model
        )
        self.requested_model = model

    def create_profile(
        self,
        species: BirdSpecies,
        context: TaxonContext,
        references: list[ReferencePhoto],
        reference_paths: list[Path],
        output_path: Path,
        log_path: Path,
        *,
        allowed_domains: tuple[str, ...],
        prior_profile: SpeciesProfileData | None = None,
        profile_conflicts: tuple[ProfileConflict, ...] = (),
    ) -> SpeciesProfileData:
        return self.runner.create_profile(
            species,
            context,
            references,
            reference_paths,
            output_path,
            log_path,
            allowed_domains=allowed_domains,
            prior_profile=prior_profile,
            profile_conflicts=profile_conflicts,
        )

    def generate_plate(
        self,
        species: BirdSpecies,
        profile: SpeciesProfileData,
        references: list[ReferencePhoto],
        reference_paths: list[Path],
        output_path: Path,
        log_path: Path,
        correction_findings: tuple[str, ...] = (),
        *,
        correction_source_path: Path | None = None,
        invariant_findings: tuple[str, ...] = (),
    ) -> Path:
        return self.runner.generate_plate(
            species,
            profile,
            references,
            reference_paths,
            output_path,
            log_path,
            correction_findings,
            correction_source_path=correction_source_path,
            invariant_findings=invariant_findings,
        )

    def review_plate(
        self,
        species: BirdSpecies,
        profile: SpeciesProfileData,
        references: list[ReferencePhoto],
        plate_path: Path,
        reference_paths: list[Path],
        output_path: Path,
        log_path: Path,
        *,
        allowed_domains: tuple[str, ...],
        prior_corrections: tuple[str, ...] = (),
        prior_profile_conflicts: tuple[ProfileConflict, ...] = (),
    ) -> QualityReview:
        return self.runner.review_plate(
            species,
            profile,
            references,
            plate_path,
            reference_paths,
            output_path,
            log_path,
            allowed_domains=allowed_domains,
            prior_corrections=prior_corrections,
            prior_profile_conflicts=prior_profile_conflicts,
        )


class LocalStackBackend:
    """OpenAI-compatible chat/image backend for the owner's local LLM stack.

    Capability mapping measured 2026-10-06 (docs/DECISIONS.md D-023):
    Qwen3.8 serves profile (reasoning_effort-limited + response_format
    json_schema) and review (vision via image_url content blocks); the
    configured image model serves plate generation (edits for corrections).
    """

    def __init__(
        self,
        base_url: str,
        token: str,
        chat_model: str,
        image_model: str,
        *,
        effort: str = "low",
        image_size: str = "1200x1600",
        image_steps: int = 8,
        edit_capable: bool = False,
        timeout_seconds: int = 1800,
        description: str | None = None,
        transport: Transport | None = None,
        fetch_pages: PageFetcher | None = None,
        composite: bool = False,
        store: Path | None = None,
    ) -> None:
        if effort not in {"off", "low", "medium", "high"}:
            raise GenerationError(f"Unsupported reasoning effort: {effort!r}")
        base = base_url.rstrip("/")
        if not base.endswith("/v1"):
            base = f"{base}/v1"
        self.base_url = base
        self.token = token
        self.chat_model = chat_model
        self.image_model = image_model
        self.effort = effort
        self.image_size = image_size
        self.image_steps = image_steps
        self.edit_capable = edit_capable
        self.timeout_seconds = timeout_seconds
        self.transport = transport or _default_transport
        self.fetch_pages = fetch_pages or fetch_species_pages
        self._pages: dict[int, list[SourcePage]] = {}
        self.composite = composite
        self.store = store or Path("plate-store")
        if composite and not edit_capable:
            raise GenerationError("Composite plates need an edit-capable image model")
        self.generator_description = (
            description
            or f"local LLM stack: {image_model} (chat: {chat_model}, effort: {effort})"
        )
        self.requested_model = image_model

    # -- transport ----------------------------------------------------------

    def _headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.token}",
        }

    def _post(self, path: str, payload: dict[str, object]) -> tuple[int, object]:
        return self._send(path, json.dumps(payload).encode("utf-8"), self._headers())

    def _post_form(
        self, path: str, fields: dict[str, object], images: list[Path]
    ) -> tuple[int, object]:
        """POST multipart/form-data, the only body the stack's edit route accepts."""
        body, content_type = _multipart(fields, images)
        return self._send(path, body, {**self._headers(), "Content-Type": content_type})

    def _send(self, path: str, body: bytes, headers: dict[str, str]) -> tuple[int, object]:
        status, raw = self.transport(
            "POST", f"{self.base_url}{path}", body, headers, self.timeout_seconds
        )
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            parsed = raw[:2000]
        return status, parsed

    def _log_run(
        self, log_path: Path, label: str, payload_summary: str, status: int, parsed: object
    ) -> None:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            body = json.dumps(parsed, ensure_ascii=False)
        except (TypeError, ValueError):
            body = str(parsed)
        if len(body) > 100_000:
            body = body[:100_000] + "\n… (truncated)"
        log_path.write_text(
            f"BACKEND: local-stack {label}\nSUMMARY: {payload_summary}\n\n"
            f"STATUS: {status}\nRESPONSE:\n{body}"
        )

    # -- chat ---------------------------------------------------------------

    def _chat(
        self,
        label: str,
        schema_name: str,
        schema: dict[str, object],
        text: str,
        image_paths: Sequence[Path | bytes],
        log_path: Path,
        max_tokens: int = 16_000,
    ) -> object:
        content: object
        if image_paths:
            content = [{"type": "text", "text": text}]
            for image in image_paths:
                content.append(
                    {"type": "image_url", "image_url": {"url": _image_data_url(image)}}
                )
        else:
            content = text
        payload: dict[str, object] = {
            "model": self.chat_model,
            "messages": [{"role": "user", "content": content}],
            "max_tokens": max_tokens,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": schema_name, "schema": schema},
            },
        }
        if self.effort == "off":
            payload["chat_template_kwargs"] = {"enable_thinking": False}
        else:
            payload["reasoning_effort"] = self.effort
        summary = (
            f"model={self.chat_model} effort={self.effort} prompt_chars={len(text)} "
            f"images={len(image_paths)} schema={schema_name}"
        )
        status, parsed = self._post("/chat/completions", payload)
        self._log_run(log_path, "chat", summary, status, parsed)
        if status != 200:
            raise GenerationError(f"Local stack chat failed (HTTP {status}): {parsed!r:.500}")
        if not isinstance(parsed, dict):
            raise GenerationError(f"Local stack chat reply was not JSON: {parsed!r:.300}")
        message = (((parsed.get("choices") or [{}])[0]).get("message") or {})
        body = message.get("content")
        if not isinstance(body, str) or not body.strip():
            raise GenerationError(
                f"Local stack returned empty content (finish="
                f"{((parsed.get('choices') or [{}])[0]).get('finish_reason')!r})"
            )
        return _extract_json_object(body)

    # -- three methods ------------------------------------------------------

    def create_profile(
        self,
        species: BirdSpecies,
        context: TaxonContext,
        references: list[ReferencePhoto],
        reference_paths: list[Path],
        output_path: Path,
        log_path: Path,
        *,
        allowed_domains: tuple[str, ...],
        prior_profile: SpeciesProfileData | None = None,
        profile_conflicts: tuple[ProfileConflict, ...] = (),
    ) -> SpeciesProfileData:
        pages = self._source_pages(species, allowed_domains)
        prompt = profile_prompt(
            species,
            context,
            references,
            allowed_domains,
            prior_profile=prior_profile,
            profile_conflicts=profile_conflicts,
        ) + source_prompt(pages)
        listed = {page.url for page in pages}
        problem = ""
        for _ in range(3):
            raw = self._chat("profile", "species_profile", PROFILE_SCHEMA, prompt + problem,
                             reference_paths, log_path)
            if isinstance(raw.get("measurements"), dict):
                raw["measurements"] = {name: tidy_range(value) if isinstance(value, str) else value
                                       for name, value in raw["measurements"].items()}
            if isinstance(raw.get("field_marks"), list):
                raw["field_marks"] = [mark[:1].upper() + mark[1:] if isinstance(mark, str) else mark
                                      for mark in raw["field_marks"]]
            try:
                draft = parse_species_profile(raw, allowed_domains)
                guard_profile_identity(draft, species)
            except GenerationError as exc:
                problem = f"\n\nYour previous answer was rejected: {exc}"
                continue
            unlisted = [s["url"] for s in draft["sources"] if s["url"] not in listed]
            bad = unsupported_measurements(dict(draft["measurements"]), pages)
            if self.composite and not bad:
                try:
                    scale_bounds(draft["measurements"]["length"])
                except ValueError:
                    bad = [f"length: {draft['measurements']['length']} (no readable length)"]
            unbacked: list[str] = []
            if not unlisted and not bad:
                statements = [*draft["field_marks"], draft["habitat"], draft["behavior"]]
                checks = self._chat(
                    "profile-check", "evidence", EVIDENCE_SCHEMA,
                    evidence_prompt(statements, species.common_name, pages), [], log_path)
                unbacked = unsupported_statements(statements, checks, pages)
                kept = [mark for mark in draft["field_marks"] if mark not in unbacked]
                if len(kept) >= 4 and not set(statements[-2:]) & set(unbacked):
                    raw["field_marks"] = kept
                    break
            problem = (
                f"\n\nYour previous answer was rejected. Measurements: {bad or 'fine'}. "
                f"Sources that are not listed pages: {unlisted or 'none'}. Statements the pages "
                f"do not back up: {unbacked or 'none'}."
            )
        else:
            raise GenerationError(f"Local profile is not backed by its sources.{problem[2:]}")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(raw, indent=2, sort_keys=True))
        profile = parse_species_profile(raw, allowed_domains)
        guard_profile_identity(profile, species)
        return profile

    def _source_pages(
        self, species: BirdSpecies, allowed_domains: tuple[str, ...]
    ) -> list[SourcePage]:
        """The species' downloaded pages; one download serves the profile and its reviews."""
        pages = self._pages.get(species.taxon_id) or self.fetch_pages(species, allowed_domains)
        if len(pages) < 2:
            raise GenerationError(
                f"Found {len(pages)} source page(s) for {species.common_name}; "
                "a profile or review needs at least two"
            )
        self._pages[species.taxon_id] = pages
        return pages

    def generate_plate(
        self,
        species: BirdSpecies,
        profile: SpeciesProfileData,
        references: list[ReferencePhoto],
        reference_paths: list[Path],
        output_path: Path,
        log_path: Path,
        correction_findings: tuple[str, ...] = (),
        *,
        correction_source_path: Path | None = None,
        invariant_findings: tuple[str, ...] = (),
    ) -> Path:
        if self.composite:
            corrections = tuple(dict.fromkeys((*correction_findings, *invariant_findings)))
            image = self.compose_plate(
                species, profile, reference_paths, output_path.parent / "art", log_path,
                corrections)
            image.save(output_path, format="PNG")
            return output_path
        prompt = _strip_plate_delivery_procedures(
            plate_prompt(
                species,
                profile,
                references,
                output_path,
                correction_findings,
                invariant_findings=invariant_findings,
                has_correction_source=correction_source_path is not None,
            )
        )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        if correction_source_path is not None:
            if not self.edit_capable:
                raise GenerationError(
                    "Correction attempts need an edit-capable image backend "
                    f"(configured image model: {self.image_model}); enable "
                    "[local_stack].edit_capable only after verifying the stack's "
                    "image-edit route (docs/DECISIONS.md D-023, OF-L1-era probe)."
                )
        payload: dict[str, object] = {
            "model": self.image_model,
            "prompt": prompt,
            "size": self.image_size,
            "steps": self.image_steps,
            "n": 1,
        }
        label = "plate" if correction_source_path is None else "plate-edit"
        summary = (
            f"model={self.image_model} size={self.image_size} steps={self.image_steps} "
            f"prompt_chars={len(prompt)} correction={'yes' if correction_source_path else 'no'}"
        )
        if correction_source_path is None:
            status, parsed = self._post("/images/generations", {**payload, "enhance": False})
        else:
            status, parsed = self._post_form(
                "/images/edits",
                {**payload, "enhance": "false", "response_format": "b64_json"},
                [correction_source_path, *reference_paths],
            )
        self._log_run(log_path, label, summary, status, parsed)
        if status != 200:
            raise GenerationError(
                f"Local stack image generation failed (HTTP {status}): {parsed!r:.500}"
            )
        data = parsed.get("data") if isinstance(parsed, dict) else None
        if not isinstance(data, list) or not data:
            raise GenerationError(f"Local stack image response has no data: {parsed!r:.300}")
        b64 = (data[0] or {}).get("b64_json")
        if not isinstance(b64, str) or not b64:
            raise GenerationError(f"Local stack image response has no b64_json: {parsed!r:.300}")
        output_path.write_bytes(base64.b64decode(b64))
        if not output_path.is_file() or output_path.stat().st_size == 0:
            raise GenerationError(f"Local stack did not create the requested plate: {output_path}")
        return output_path

    def compose_plate(
        self,
        species: BirdSpecies,
        profile: SpeciesProfileData,
        reference_paths: list[Path],
        art: Path,
        log_path: Path,
        corrections: tuple[str, ...] = (),
    ) -> Image.Image:
        """Let the image model paint the bird, wing and head, and set the rest in
        code. Files already in ``art`` are reused."""
        from .plate import artwork, reword

        reword.configure(self.base_url, self.chat_model, self.token, self.store)

        def chat(
            prompt: str, images: list[bytes], name: str, schema: dict[str, object]
        ) -> object:
            return self._chat(name, name, schema, prompt, images,
                              log_path.with_suffix(f".{name}.log"))

        art.mkdir(parents=True, exist_ok=True)
        facts = cast("dict[str, object]", profile)
        try:
            photos = [artwork.photo_bytes(path) for path in reference_paths]
            brief_path = art / "brief.json"
            if not brief_path.exists():
                brief = artwork.make_brief(facts, photos, chat)
                brief_path.write_text(json.dumps(brief, indent=1))
            brief = json.loads(brief_path.read_text())
            artwork.paint_all(facts, brief, photos, self._paint, art, corrections)
            artwork.find_support(art, chat)
            report: dict[str, object] = {}
            image, changes = artwork.assemble(facts, species, brief, art, report=report)
        except GenerationError:
            raise
        except Exception as exc:  # one bad drawing must not end the generation cycle
            raise GenerationError(
                f"Could not compose the plate: {type(exc).__name__}: {exc}") from exc
        (art / "report.json").write_text(
            json.dumps({"changes": changes, "fit": report}, indent=1, default=str))
        return image

    def _paint(
        self, prompt: str, images: list[bytes], size: str | None, mask: bytes | None
    ) -> bytes:
        fields: dict[str, object] = {"model": self.image_model, "prompt": prompt, "n": 1}
        if size:
            fields["size"] = size
        if mask:
            fields["mask_url"] = _image_data_url(mask)
        body, content_type = _multipart(fields, images)
        status, raw = self.transport(
            "POST", f"{self.base_url}/images/edits", body,
            {**self._headers(), "Content-Type": content_type}, self.timeout_seconds)
        if status != 200:
            raise GenerationError(f"Local stack painting failed (HTTP {status}): {raw[:500]!r}")
        if _image_mime(raw).startswith("image/"):
            return raw
        try:
            item = json.loads(raw)["data"][0]
            return base64.b64decode(item.get("b64_json") or item["url"].split(",", 1)[1])
        except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
            raise GenerationError(f"Local stack returned no painting: {raw[:300]!r}") from exc

    def review_plate(
        self,
        species: BirdSpecies,
        profile: SpeciesProfileData,
        references: list[ReferencePhoto],
        plate_path: Path,
        reference_paths: list[Path],
        output_path: Path,
        log_path: Path,
        *,
        allowed_domains: tuple[str, ...],
        prior_corrections: tuple[str, ...] = (),
        prior_profile_conflicts: tuple[ProfileConflict, ...] = (),
    ) -> QualityReview:
        pages = self._source_pages(species, allowed_domains)
        prompt = review_prompt(
            species,
            profile,
            references,
            allowed_domains,
            prior_corrections=prior_corrections,
            prior_profile_conflicts=prior_profile_conflicts,
        ) + review_sources_prompt(pages, self.composite)
        listed = {page.url.rstrip("/") for page in pages}
        problem = ""
        for _ in range(3):
            raw = self._chat("review", "quality_review", REVIEW_SCHEMA, prompt + problem,
                             [plate_path, *reference_paths], log_path)
            cited = raw.get("verification_sources")
            if not isinstance(cited, list):
                break  # _parse_review reports it
            backed = [s for s in cited if isinstance(s, dict)
                      and str(s.get("url", "")).rstrip("/") in listed]
            if len({s["url"].rstrip("/") for s in backed}) >= 2:
                raw["verification_sources"] = backed
                break
            problem = ("\n\nYour previous answer was rejected: verification_sources must name "
                       f"at least two of these pages, by exact URL: {sorted(listed)}")
        else:
            raise GenerationError("Local review did not cite two of the downloaded pages")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(raw, indent=2, sort_keys=True))
        return _parse_review(
            raw,
            profile,
            allowed_domains,
            prior_corrections=prior_corrections,
        )


def make_generation_runner(config: object, workspace: Path) -> GenerationRunner:
    """Factory at the upstream construction site (controller.py, generate_candidate).

    ``workspace`` is the same caller-supplied path the upstream code hands to
    CodexRunner (controller.py L1842-1850); the local backend does not use it
    but accepts it so the call site keeps its upstream shape.
    """
    controller = getattr(config, "controller")
    backend = getattr(controller, "backend", "codex")
    if backend == "codex":
        model = getattr(controller, "codex_model", None)
        if model is None:
            return CodexBackend(controller.codex_path, workspace)
        return CodexBackend(controller.codex_path, workspace, model=model)
    if backend == "local":
        local_stack = getattr(controller, "local_stack", None)
        if local_stack is None:
            raise GenerationError("backend = 'local' requires a [local_stack] table")
        return LocalStackBackend(
            local_stack.base_url,
            local_stack.token,
            local_stack.chat_model,
            local_stack.image_model,
            effort=local_stack.effort,
            image_size=local_stack.image_size,
            image_steps=local_stack.image_steps,
            edit_capable=local_stack.edit_capable,
            timeout_seconds=local_stack.timeout_seconds,
            composite=local_stack.composite,
            store=getattr(controller, "state_dir", workspace) / "plate-store",
        )
    raise GenerationError(f"Unknown generation backend: {backend!r}")
