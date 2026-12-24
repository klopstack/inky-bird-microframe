"""Patch ② (D-023) — backend seam tests.

The local-stack backend is exercised with an injected transport (no network);
canned model outputs are validated by the UNTOUCHED upstream parsers
(imported from codex_runner), which is the point of the seam: transport may
change, the gate may not. Style follows tests/test_codex_runner.py
(unittest + module-level fixture factories).
"""
from __future__ import annotations

import base64
import json
import struct
import unittest
from unittest import mock
import zlib
from email import message_from_bytes
from email.message import Message
from os import environ
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from inky_bird_frame.backends import (
    CodexBackend,
    LocalStackBackend,
    _strip_plate_delivery_procedures,
    make_generation_runner,
)
from inky_bird_frame.birds import BirdSpecies, TaxonContext
from inky_bird_frame.sources import SourcePage
from inky_bird_frame.codex_runner import parse_species_profile
from inky_bird_frame.config import load_config
from inky_bird_frame.errors import ConfigurationError, GenerationError

DOMAINS = ("allaboutbirds.org", "audubon.org")


def _species() -> BirdSpecies:
    return BirdSpecies(1, "Test Bird", "Avis test", 1, "test")


def _context() -> TaxonContext:
    return TaxonContext(
        taxon_id=1,
        common_name="Test Bird",
        scientific_name="Avis test",
        family="Testidae",
        summary="A test bird.",
        source_url="https://birds.example/taxa/1",
    )


def _png_bytes(width: int = 4, height: int = 4) -> bytes:
    """Tiny valid RGB PNG (test bitmaps only)."""
    row = b"\x00" + b"\x89\xc4\xf0" * width
    raw = row * height

    def chunk(tag: bytes, data: bytes) -> bytes:
        framed = tag + data
        return (
            struct.pack(">I", len(data))
            + framed
            + struct.pack(">I", zlib.crc32(framed) & 0xFFFFFFFF)
        )

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


PNG = _png_bytes()
PNG_B64 = base64.b64encode(PNG).decode("ascii")

PROFILE_OBJ = {
    "taxon_id": 1,
    "common_name": "Test Bird",
    "scientific_name": "Avis test",
    "family": "Testidae",
    "measurements": {
        "length": "10 cm",
        "wingspan": "20 cm",
        "weight": "20 g",
    },
    "field_marks": ["Mark one", "Mark two", "Mark three", "Mark four"],
    "habitat": "woodland edges",
    "behavior": "solitary forager",
    "palette": ["black", "white", "grey"],
    "sources": [
        {"title": "Guide A", "url": "https://allaboutbirds.org/guide/test-bird/adult/"},
        {"title": "Guide B", "url": "https://audubon.org/birds/identify/test-bird"},
    ],
}

REVIEW_OBJ = {
    "passed": True,
    "location_free": True,
    "species_accuracy": 5,
    "anatomy_accuracy": 5,
    "text_accuracy": 5,
    "composition_quality": 5,
    "findings": [],
    "correction_findings": [],
    "verification_sources": [
        {"title": "Guide A", "url": PROFILE_OBJ["sources"][0]["url"]},
        {"title": "Guide B", "url": PROFILE_OBJ["sources"][1]["url"]},
    ],
}


def _form_parts(body: bytes, headers: dict[str, str]) -> list[Message]:
    head = f"Content-Type: {headers['Content-Type']}\r\n\r\n".encode()
    return message_from_bytes(head + body).get_payload()


class FakeTransport:
    def __init__(self, *responses: tuple[int, object]) -> None:
        self.responses: list[tuple[int, object]] = list(responses)
        self.calls: list[dict] = []

    def __call__(self, method, url, body, headers, timeout_seconds):
        self.calls.append(
            {
                "method": method,
                "url": url,
                "body": json.loads(body) if body.startswith(b"{") else None,
                "form": _form_parts(body, headers) if not body.startswith(b"{") else None,
                "headers": headers,
                "timeout": timeout_seconds,
            }
        )
        if not self.responses:
            raise AssertionError("unexpected transport call")
        status, payload = self.responses.pop(0)
        if isinstance(payload, (dict, list)):
            return status, json.dumps(payload).encode("utf-8")
        return status, payload.encode("utf-8")

    @staticmethod
    def chat(content: str | None, finish_reason: str = "stop") -> tuple[int, object]:
        return (
            200,
            {
                "choices": [
                    {
                        "message": {"role": "assistant", "content": content},
                        "finish_reason": finish_reason,
                    }
                ]
            },
        )


CHECKS = {"checks": [{"number": n, "quote": "Length 10 cm", "supported": True}
                     for n in range(1, 7)]}
PAGES = [
    SourcePage("Guide A", PROFILE_OBJ["sources"][0]["url"], "Length 10 cm, wingspan 20 cm, 20 g"),
    SourcePage("Guide B", PROFILE_OBJ["sources"][1]["url"], "Length 11 cm, wingspan 25 cm, 30 g"),
]


def _local_backend(transport: FakeTransport) -> LocalStackBackend:
    return LocalStackBackend(
        "http://monster.test:8080",
        "sk-test",
        "Qwen3.8",
        "sensenova-u1",
        transport=transport,
        fetch_pages=lambda species, domains: PAGES,
    )


class LocalStackBackendTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.output = self.root / "out.json"
        self.log = self.root / "run.log"
        self.transport = FakeTransport()
        self.backend = _local_backend(self.transport)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _profile(self):
        return parse_species_profile(json.loads(json.dumps(PROFILE_OBJ)), DOMAINS)

    def _write_file(self, name: str, data: bytes) -> Path:
        path = self.root / name
        path.write_bytes(data)
        return path

    # -- create_profile -----------------------------------------------------

    def test_create_profile_returns_upstream_validated_profile(self) -> None:
        self.transport.responses.append(FakeTransport.chat(json.dumps(PROFILE_OBJ)))
        self.transport.responses.append(FakeTransport.chat(json.dumps(CHECKS)))
        profile = self.backend.create_profile(
            _species(), _context(), [], [], self.output, self.log,
            allowed_domains=DOMAINS,
        )
        self.assertEqual(profile["common_name"], "Test Bird")
        self.assertEqual(len(profile["field_marks"]), 4)
        # Artifact mirrors the Codex --output-schema file contract.
        self.assertEqual(json.loads(self.output.read_text()), PROFILE_OBJ)
        self.assertTrue(self.log.is_file())
        payload = self.transport.calls[0]["body"]
        self.assertEqual(payload["model"], "Qwen3.8")
        self.assertEqual(payload["reasoning_effort"], "low")
        self.assertEqual(
            payload["response_format"]["json_schema"]["name"], "species_profile")
        self.assertIn(
            "Bearer sk-test", self.transport.calls[0]["headers"]["Authorization"])

    def _create_profile(self):
        return self.backend.create_profile(
            _species(), _context(), [], [], self.output, self.log, allowed_domains=DOMAINS)

    def _reply(self, **changes) -> None:
        self.transport.responses.append(
            FakeTransport.chat(json.dumps(dict(PROFILE_OBJ, **changes))))

    def _reply_checks(self, *unsupported: int, quote: str = "Length 10 cm") -> None:
        self.transport.responses.append(FakeTransport.chat(json.dumps({"checks": [
            {"number": n, "quote": quote, "supported": n not in unsupported}
            for n in range(1, 8)]})))

    def test_create_profile_hands_the_model_the_page_text(self) -> None:
        self._reply()
        self._reply_checks()
        self._create_profile()
        sent = json.dumps(self.transport.calls[0]["body"])
        for page in PAGES:
            self.assertIn(page.text, sent)

    def test_create_profile_needs_two_pages(self) -> None:
        self.backend.fetch_pages = lambda species, domains: PAGES[:1]
        with self.assertRaisesRegex(GenerationError, "at least two"):
            self._create_profile()
        self.assertEqual(self.transport.calls, [])

    def test_create_profile_retries_then_rejects_made_up_measurements(self) -> None:
        # 10 cm is on page A and 11 cm on page B: a merged range is on neither.
        merged = dict(PROFILE_OBJ["measurements"], length="10-11 cm")
        self._reply(measurements=merged)
        self._reply()
        self._reply_checks()
        self.assertEqual(self._create_profile()["measurements"]["length"], "10 cm")
        self.assertIn("10\\u201311 cm", json.dumps(self.transport.calls[1]["body"]))
        for _ in range(3):
            self._reply(measurements=merged)
        with self.assertRaisesRegex(GenerationError, "not backed"):
            self._create_profile()

    def test_create_profile_drops_an_invented_field_mark(self) -> None:
        marks = [*PROFILE_OBJ["field_marks"], "black wingtips"]
        self._reply(field_marks=["mark one", *marks[1:]])
        self._reply_checks(5)
        self.assertEqual(self._create_profile()["field_marks"], marks[:4])
        self.assertEqual(json.loads(self.output.read_text())["field_marks"], marks[:4])

    def test_create_profile_rejects_quotes_that_are_not_on_a_page(self) -> None:
        for _ in range(3):
            self._reply()
            self._reply_checks(quote="a sentence nobody wrote")
        with self.assertRaisesRegex(GenerationError, "woodland edges"):
            self._create_profile()

    def test_create_profile_rejects_a_source_it_was_not_given(self) -> None:
        other = [{"title": "X", "url": "https://audubon.org/other"}, PROFILE_OBJ["sources"][0]]
        for _ in range(3):
            self._reply(sources=other)
        with self.assertRaisesRegex(GenerationError, "audubon.org/other"):
            self._create_profile()

    def test_create_profile_enforces_identity_guard(self) -> None:
        wrong = dict(PROFILE_OBJ, scientific_name="Other avis")
        self.transport.responses.extend([FakeTransport.chat(json.dumps(wrong))] * 3)
        with self.assertRaises(GenerationError) as ctx:
            self.backend.create_profile(
                _species(), _context(), [], [], self.output, self.log,
                allowed_domains=DOMAINS,
            )
        self.assertIn("identity", str(ctx.exception))

    def test_create_profile_enforces_domain_gate_via_upstream_parser(self) -> None:
        bad = json.loads(json.dumps(PROFILE_OBJ))
        bad["sources"][0]["url"] = "https://evil.example/x"
        self.transport.responses.extend([FakeTransport.chat(json.dumps(bad))] * 3)
        with self.assertRaises(GenerationError):
            self.backend.create_profile(
                _species(), _context(), [], [], self.output, self.log,
                allowed_domains=DOMAINS,
            )

    def test_create_profile_rejects_empty_content(self) -> None:
        self.transport.responses.append(
            FakeTransport.chat(None, finish_reason="length"))
        with self.assertRaises(GenerationError) as ctx:
            self.backend.create_profile(
                _species(), _context(), [], [], self.output, self.log,
                allowed_domains=DOMAINS,
            )
        self.assertIn("empty content", str(ctx.exception))
        self.assertIn("length", str(ctx.exception))

    def test_create_profile_surfaces_http_error_with_body(self) -> None:
        self.transport.responses.append((502, {"error": {"message": "boom"}}))
        with self.assertRaises(GenerationError) as ctx:
            self.backend.create_profile(
                _species(), _context(), [], [], self.output, self.log,
                allowed_domains=DOMAINS,
            )
        self.assertIn("502", str(ctx.exception))
        self.assertIn("boom", str(ctx.exception))

    # -- generate_plate -------------------------------------------------------

    def test_generate_plate_writes_bitmap_and_sends_clean_prompt(self) -> None:
        plate_out = self.root / "portrait.png"
        self.transport.responses.append((200, {"data": [{"b64_json": PNG_B64}]}))
        result = self.backend.generate_plate(
            _species(), self._profile(), [], [], plate_out, self.log,
        )
        self.assertEqual(result, plate_out)
        self.assertEqual(plate_out.read_bytes(), PNG)
        payload = self.transport.calls[0]["body"]
        self.assertEqual(payload["model"], "sensenova-u1")
        self.assertTrue(self.transport.calls[0]["url"].endswith("/images/generations"))
        self.assertNotIn("built-in image generation tool", payload["prompt"])
        self.assertIn("Test Bird", payload["prompt"])

    def test_generate_plate_missing_image_payload_raises(self) -> None:
        self.transport.responses.append((200, {"data": []}))
        with self.assertRaises(GenerationError):
            self.backend.generate_plate(
                _species(), self._profile(), [], [], self.root / "p.png", self.log,
            )

    def test_correction_without_edit_capability_raises_without_network(self) -> None:
        self.assertFalse(self.backend.edit_capable)
        source = self._write_file("source.png", PNG)
        with self.assertRaises(GenerationError) as ctx:
            self.backend.generate_plate(
                _species(), self._profile(), [], [], self.root / "p.png", self.log,
                correction_findings=("bill too long",),
                correction_source_path=source,
            )
        self.assertIn("edit", str(ctx.exception))
        self.assertEqual(self.transport.calls, [])

    def _composite(self) -> LocalStackBackend:
        return LocalStackBackend(
            "http://monster.test:8080", "sk-test", "Qwen", "qwen-image", edit_capable=True,
            composite=True, store=self.root / "store", transport=self.transport,
            fetch_pages=lambda species, domains: PAGES)

    def test_composite_needs_an_edit_capable_model(self) -> None:
        with self.assertRaises(GenerationError):
            LocalStackBackend("http://x.test", "t", "c", "i", composite=True)

    def test_composite_plate_passes_corrections_and_saves_the_image(self) -> None:
        from PIL import Image

        backend = self._composite()
        with mock.patch.object(backend, "compose_plate",
                               return_value=Image.new("RGB", (6, 8))) as compose:
            out = backend.generate_plate(
                _species(), self._profile(), [], [], self.root / "p.png", self.log,
                ("one leg",), correction_source_path=self.root / "old.png",
                invariant_findings=("bill length", "one leg"))
        self.assertEqual(compose.call_args.args[-1], ("one leg", "bill length"))
        self.assertTrue(out.read_bytes().startswith(b"\x89PNG"))
        self.assertEqual(self.transport.calls, [])

    def test_paint_accepts_both_reply_forms_and_reports_errors(self) -> None:
        backend = self._composite()
        backend.transport = lambda *args: (200, PNG)
        self.assertEqual(backend._paint("p", [PNG], "1200x900", None), PNG)
        backend.transport = lambda *args: (200, json.dumps(
            {"data": [{"b64_json": PNG_B64}]}).encode())
        self.assertEqual(backend._paint("p", [PNG], None, PNG), PNG)
        for reply in ((500, b"boom"), (200, b"{}"), (200, b"nonsense")):
            backend.transport = lambda *args, reply=reply: reply
            with self.assertRaises(GenerationError):
                backend._paint("p", [PNG], None, None)

    def test_composite_wraps_drawing_errors(self) -> None:
        from http.client import IncompleteRead

        from inky_bird_frame.plate.text_panels import Overflow

        for error in (ValueError("x"), Overflow("no layout"), IncompleteRead(b"")):
            with (mock.patch("inky_bird_frame.plate.artwork.make_brief", side_effect=error),
                  self.assertRaisesRegex(GenerationError, "Could not compose")):
                self._composite().compose_plate(
                    _species(), self._profile(), [], self.root / "art", self.log)

    def test_correction_uses_edit_route_with_source_first(self) -> None:
        self.backend.edit_capable = True
        source = self._write_file("source.jpg", b"\xff\xd8\xff\xe0reference-bytes")
        reference = self._write_file("ref.png", PNG)
        self.transport.responses.append((200, {"data": [{"b64_json": PNG_B64}]}))
        self.backend.generate_plate(
            _species(), self._profile(), [], [reference], self.root / "p.png", self.log,
            correction_findings=("bill too long",),
            correction_source_path=source,
        )
        call = self.transport.calls[0]
        self.assertTrue(call["url"].endswith("/images/edits"))
        form = call["form"]
        images = [
            part
            for part in form
            if part.get_param("name", header="content-disposition") == "image"
        ]
        self.assertEqual(images[0].get_payload(decode=True), source.read_bytes())
        self.assertEqual(images[0].get_content_type(), "image/jpeg")
        self.assertEqual(images[1].get_payload(decode=True), reference.read_bytes())
        fields = {
            part.get_param("name", header="content-disposition"): part.get_payload(decode=True)
            for part in form
        }
        self.assertEqual(fields["model"], self.backend.image_model.encode())
        self.assertIn(b"Image 1 is the correction edit target", fields["prompt"])

    # -- review_plate -----------------------------------------------------------

    def test_review_plate_orders_plate_first_then_references(self) -> None:
        plate = self._write_file("plate.png", PNG)
        ref = self._write_file("ref.jpg", b"\xff\xd8\xff\xe0reference-bytes")
        self.transport.responses.append(FakeTransport.chat(json.dumps(REVIEW_OBJ)))
        review = self.backend.review_plate(
            _species(), self._profile(), [], plate, [ref], self.output, self.log,
            allowed_domains=DOMAINS,
        )
        self.assertTrue(review.passed)
        self.assertEqual(len(review.verification_sources), 2)
        self.assertEqual(json.loads(self.output.read_text()), REVIEW_OBJ)
        content = self.transport.calls[0]["body"]["messages"][0]["content"]
        self.assertIsInstance(content, list)
        self.assertEqual(content[0]["type"], "text")
        # Plate first, then references (mirrors codex_runner.py L317 image order).
        plate_b64 = base64.b64encode(plate.read_bytes()).decode()
        ref_b64 = base64.b64encode(ref.read_bytes()).decode()
        urls = [item["image_url"]["url"] for item in content[1:]
                if item.get("type") == "image_url"]
        self.assertEqual(
            urls,
            [f"data:image/png;base64,{plate_b64}",
             f"data:image/jpeg;base64,{ref_b64}"],
        )
        self.assertEqual(
            self.transport.calls[0]["body"]["response_format"]["json_schema"]["name"],
            "quality_review",
        )

    def _review(self):
        return self.backend.review_plate(
            _species(), self._profile(), [], self._write_file("p.png", PNG), [],
            self.output, self.log, allowed_domains=DOMAINS)

    def test_review_needs_source_pages(self) -> None:
        self.backend.fetch_pages = lambda species, domains: []
        with self.assertRaisesRegex(GenerationError, "at least two"):
            self._review()
        self.assertEqual(self.transport.calls, [])

    def test_review_may_only_cite_downloaded_pages(self) -> None:
        real = REVIEW_OBJ["verification_sources"]
        made_up = {"title": "X", "url": "https://allaboutbirds.org/guide/Made_Up"}
        bad = dict(REVIEW_OBJ, verification_sources=[made_up, real[0]])
        extra = dict(REVIEW_OBJ, verification_sources=[*real, made_up])
        self.transport.responses.extend(
            FakeTransport.chat(json.dumps(reply)) for reply in (bad, extra))
        self.assertEqual(len(self._review().verification_sources), 2)
        self.assertEqual(len(self.transport.calls), 2)
        self.transport.responses.extend([FakeTransport.chat(json.dumps(bad))] * 3)
        with self.assertRaisesRegex(GenerationError, "did not cite"):
            self._review()

    def test_reply_cut_off_is_a_generation_error(self) -> None:
        from http.client import IncompleteRead

        from inky_bird_frame.backends import _default_transport

        with (mock.patch("urllib.request.urlopen", side_effect=IncompleteRead(b"")),
              self.assertRaises(GenerationError)):
            _default_transport("POST", "http://x.test", b"", {}, 1)

    def test_review_plate_failures_flow_through_upstream_parser(self) -> None:
        bad = dict(REVIEW_OBJ, species_accuracy="five")
        self.transport.responses.append(FakeTransport.chat(json.dumps(bad)))
        with self.assertRaises(GenerationError):
            self.backend.review_plate(
                _species(), self._profile(), [], self._write_file("p.png", PNG), [],
                self.output, self.log, allowed_domains=DOMAINS,
            )


FACTORY_CONFIG = """
[discovery]
zip_code = "12345"
radius_km = 8
species_limit = 50
window = "last-30-days"

[controller]
codex_path = "{codex_path}"
workspace_dir = "."
catalog_dir = "catalog"
state_dir = "var/controller"
bind_host = "127.0.0.1"
port = 8793
references_per_species = 4
generations_per_cycle = 1
max_generation_attempts = 3

[display_node]
controller_url = "http://controller.test:8793"
state_dir = "var/display"
rotation_mode = "shuffle_bag"
"""

LOCAL_SECTION = """
[local_stack]
base_url = "http://monster.test:8080"
token_env = "TEST_LOCAL_STACK_TOKEN"
chat_model = "Qwen3.8"
image_model = "sensenova-u1"
effort = "low"
"""


class FactoryDispatchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dir = TemporaryDirectory()
        self.exe = Path(self.dir.name) / "codex"
        self.exe.write_text("#!/bin/sh\nexit 0\n")
        self.exe.chmod(0o755)

    def tearDown(self) -> None:
        self.dir.cleanup()

    def _load(self, text: str):
        path = Path(self.dir.name) / "config.toml"
        path.write_text(text.format(codex_path=str(self.exe)))
        return load_config(path)

    def test_default_backend_is_codex(self) -> None:
        config = self._load(FACTORY_CONFIG)
        self.assertEqual(config.controller.backend, "codex")
        self.assertIsNone(config.controller.local_stack)
        self.assertIsInstance(
            make_generation_runner(config, config.controller.workspace_dir),
            CodexBackend,
        )

    def test_local_backend_round_trip(self) -> None:
        with patch.dict(environ, {"TEST_LOCAL_STACK_TOKEN": "sk-from-env"}):
            config = self._load(
                FACTORY_CONFIG.replace(
                    "[controller]\n", '[controller]\nbackend = "local"\n', 1
                )
                + LOCAL_SECTION
            )
            runner = make_generation_runner(config, config.controller.workspace_dir)
        self.assertIsInstance(runner, LocalStackBackend)
        self.assertEqual(runner.token, "sk-from-env")
        self.assertEqual(runner.chat_model, "Qwen3.8")
        self.assertEqual(runner.image_model, "sensenova-u1")
        self.assertEqual(runner.effort, "low")
        self.assertTrue(runner.base_url.endswith("/v1"))

    def test_local_backend_requires_local_stack_section(self) -> None:
        with self.assertRaises(ConfigurationError):
            self._load(FACTORY_CONFIG.replace(
                "[controller]\n", '[controller]\nbackend = "local"\n', 1))

    def test_unknown_backend_rejected(self) -> None:
        with self.assertRaises(ConfigurationError):
            self._load(FACTORY_CONFIG.replace(
                "[controller]\n", '[controller]\nbackend = "claude"\n', 1))

    def test_local_stack_section_requires_local_backend(self) -> None:
        with self.assertRaises(ConfigurationError):
            self._load(FACTORY_CONFIG + LOCAL_SECTION)

    def test_direct_and_env_token_are_mutually_exclusive(self) -> None:
        section = LOCAL_SECTION.replace(
            'token_env = "TEST_LOCAL_STACK_TOKEN"',
            'token = "sk-direct"\ntoken_env = "TEST_LOCAL_STACK_TOKEN"',
        )
        with self.assertRaises(ConfigurationError):
            self._load(FACTORY_CONFIG + section)

    def test_invalid_image_size_rejected(self) -> None:
        with self.assertRaises(ConfigurationError):
            self._load(FACTORY_CONFIG + LOCAL_SECTION + 'image_size = "wide"\n')

    def test_bad_effort_rejected(self) -> None:
        with self.assertRaises(ConfigurationError):
            self._load(
                (FACTORY_CONFIG + LOCAL_SECTION).replace(
                    'effort = "low"', 'effort = "maximal"'))


class PlatePromptTrimTests(unittest.TestCase):
    def test_strips_only_the_delivery_tail(self) -> None:
        prompt = (
            "Subject specs stay.\n\n"
            "Generate exactly one image using the built-in image generation tool. "
            "Copy the bitmap to X."
        )
        trimmed = _strip_plate_delivery_procedures(prompt)
        self.assertTrue(trimmed.startswith("Subject specs stay."))
        self.assertNotIn("built-in", trimmed)
        self.assertNotIn("Copy the bitmap", trimmed)

    def test_no_marker_leaves_prompt_intact(self) -> None:
        prompt = "Pure specs only.\n"
        self.assertEqual(
            _strip_plate_delivery_procedures(prompt).rstrip(), "Pure specs only.")


if __name__ == "__main__":
    unittest.main()
