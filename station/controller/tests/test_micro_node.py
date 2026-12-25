from __future__ import annotations

import hashlib
import io
import json
import random
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from PIL import Image

from inky_bird_frame.catalog import CatalogEntry
from inky_bird_frame.config import DisplayNodeConfig, RotationMode
from inky_bird_frame.display_node import DisplayState, select_display_entry
from inky_bird_frame.micro_node import MicroNode, _with_cooldown
from inky_bird_frame.micro_pack import FRAME_BYTES
from inky_bird_frame.server import CatalogRequestHandler


def _png(color: tuple[int, int, int]) -> bytes:
    output = io.BytesIO()
    Image.new("RGB", (1600, 1200), color).save(output, format="PNG")
    return output.getvalue()


IMAGES = {1: _png((0, 0, 0)), 2: _png((255, 0, 0)), 3: _png((0, 0, 255))}


class CooldownTests(unittest.TestCase):
    CONFIG = DisplayNodeConfig("http://unused", Path("."), RotationMode.SHUFFLE_BAG)

    @staticmethod
    def entries(heard: dict[int, str | None]) -> list[CatalogEntry]:
        return [
            CatalogEntry(t, f"Bird {t}", f"Avis {t}", f"bird-{t}", "p", "0", "d", "0", "a", 1, at)
            for t, at in heard.items()
        ]

    def step(self, state: DisplayState, heard: dict[int, str | None]) -> tuple[int, DisplayState]:
        state, entries = _with_cooldown(state, self.entries(heard))
        chosen = select_display_entry(state, entries, self.CONFIG)
        return chosen.selected.taxon_id, DisplayState(
            last_taxon_id=chosen.selected.taxon_id,
            shuffle_bag_remaining=tuple(chosen.shuffle_bag_remaining),
            shuffle_bag_seen=tuple(chosen.shuffle_bag_seen),
            last_prioritized_detection_at=chosen.prioritized_at,
            prioritized_detection_taxa=tuple(chosen.prioritized_taxa),
        )

    def test_just_heard_goes_first_only_after_its_cooldown(self) -> None:
        heard: dict[int, str | None] = dict.fromkeys(range(1, 11))
        shown, state = [], DisplayState()
        for minute in range(30):                # bird 1 is heard before every poll
            heard[1] = f"2026-12-25T10:{minute:02}:00+00:00"
            taxon, state = self.step(state, heard)
            shown.append(taxon)
        self.assertEqual([i for i, t in enumerate(shown) if t == 1], [0, 6, 12, 18, 24])

    def test_busy_birds_do_not_crowd_out_the_others(self) -> None:
        rng = random.Random(4)
        count, state = 45, DisplayState()
        heard: dict[int, str | None] = dict.fromkeys(range(1, count + 1))
        last: dict[int, int] = {}
        gaps: list[int] = []
        for i in range(600):
            minute = 11 * i
            for _ in range(6):                  # mostly the same few birds
                taxon = min(count, 1 + int(rng.expovariate(0.2)))
                heard[taxon] = (
                    f"2026-12-{1 + minute // 1440:02}T{minute // 60 % 24:02}:{minute % 60:02}:00+00:00"
                )
            taxon, state = self.step(state, heard)
            if taxon in last:
                gaps.append(i - last[taxon])
            last[taxon] = i
        self.assertEqual(set(last), set(heard))
        self.assertGreater(min(gaps), count // 2)
        self.assertLess(max(gaps), 4 * count)   # nobody waits for ever

    def test_changing_and_tiny_collections(self) -> None:
        only, state = self.step(DisplayState(), {1: None})
        self.assertEqual((only, self.step(state, {1: None})[0]), (1, 1))
        state = DisplayState(last_taxon_id=2, shuffle_bag_seen=(1, 2))
        self.assertEqual(self.step(state, {1: None, 2: None})[0], 1)
        self.assertEqual(self.step(state, {1: None, 2: None, 3: None})[0], 3)   # new bird next
        self.assertEqual(self.step(state, {2: None})[0], 2)                     # 1 withdrawn


class MicroRouteTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.state = self.root / "state"
        self.state.mkdir()
        self.write_catalog(1, 2, 3)
        handler = type(
            "Handler",
            (CatalogRequestHandler,),
            {
                "catalog_dir": self.root,
                "active_catalog_path": self.state / "active-catalog.json",
                "state_dir": self.state,
                "micro_node": MicroNode(
                    DisplayNodeConfig("http://unused", self.root, RotationMode.SEQUENTIAL),
                    self.root,
                    self.state / "micro",
                ),
            },
        )
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        self.port = server.server_port
        self.addCleanup(thread.join)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

    def write_catalog(self, *taxa: int, detections: dict[int, str] | None = None) -> None:
        species = []
        for taxon in taxa:
            directory = f"species/{taxon}-bird-{taxon}"
            (self.root / directory).mkdir(parents=True, exist_ok=True)
            (self.root / directory / "display.png").write_bytes(IMAGES[taxon])
            digest = hashlib.sha256(IMAGES[taxon]).hexdigest()
            entry: dict[str, object] = {
                "taxon_id": taxon,
                "common_name": f"Bird {taxon}",
                "scientific_name": f"Avis {taxon}",
                "slug": f"bird-{taxon}",
                "portrait_path": f"{directory}/portrait.png",
                "portrait_sha256": digest,
                "display_path": f"{directory}/display.png",
                "display_sha256": digest,
                "approved_at": "2026-07-10T00:00:00+00:00",
            }
            if detections and taxon in detections:
                entry["latest_detection_at"] = detections[taxon]
            species.append(entry)
        payload = {
            "schema_version": 1,
            "generated_at": "2026-07-10T00:00:00+00:00",
            "species": species,
        }
        (self.state / "active-catalog.json").write_text(json.dumps(payload))

    def get(self, path: str, headers: dict[str, str] | None = None) -> tuple[int, bytes, Any]:
        connection = HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            connection.request("GET", path, headers=headers or {})
            response = connection.getresponse()
            return response.status, response.read(), response.headers
        finally:
            connection.close()

    def poll(self, last: str = "", drawn: int = 0) -> dict[str, Any]:
        status, body, _headers = self.get(f"/v1/micro/manifest?node=mf-1&last={last}&drawn={drawn}")
        self.assertEqual(status, 200, body)
        result: dict[str, Any] = json.loads(body)
        return result

    def test_frame_download_matches_manifest(self) -> None:
        current = self.poll()["current"]
        status, body, headers = self.get(f"/v1/micro/frame/{current['seq']}")

        self.assertEqual(status, 200)
        self.assertEqual(len(body), FRAME_BYTES)
        self.assertEqual(current["bytes"], FRAME_BYTES)
        self.assertEqual(hashlib.sha256(body).hexdigest(), current["sha256"])
        self.assertEqual(headers["Content-SHA256"], current["sha256"])

    def test_unacknowledged_plate_is_offered_again(self) -> None:
        first = self.poll()

        self.assertEqual(self.poll(), first)
        self.assertEqual(self.poll("0" * 64), first)
        self.assertFalse((self.state / "micro/state.json").exists())

    def test_acknowledged_plate_advances_rotation_and_retires_frame(self) -> None:
        first = self.poll()["current"]
        second = self.poll(first["sha256"])["current"]

        self.assertEqual((first["taxon"], second["taxon"]), (1, 2))
        self.assertGreater(second["seq"], first["seq"])
        self.assertEqual(self.get(f"/v1/micro/frame/{first['seq']}")[0], 404)
        third = self.poll(second["sha256"])["current"]
        self.assertEqual(third["taxon"], 3)

    def test_single_plate_becomes_unchanged(self) -> None:
        self.write_catalog(1)
        sha256 = self.poll()["current"]["sha256"]

        self.assertEqual(self.poll(sha256), {"schema": 1, "unchanged": True})
        self.assertEqual(self.poll(sha256), {"schema": 1, "unchanged": True})

    def test_new_detection_replaces_outstanding_offer(self) -> None:
        self.assertEqual(self.poll()["current"]["taxon"], 1)
        self.write_catalog(1, 2, 3, detections={3: "2026-07-11T00:00:00+00:00"})
        detected = self.poll()["current"]

        self.assertEqual(detected["taxon"], 3)
        self.assertEqual(self.poll()["current"], detected)
        self.assertEqual(self.poll(detected["sha256"])["current"]["taxon"], 1)

    def test_withdrawn_plate_is_not_offered_again(self) -> None:
        self.assertEqual(self.poll()["current"]["taxon"], 1)
        self.write_catalog(2, 3)

        self.assertEqual(self.poll()["current"]["taxon"], 2)

    def test_reset_controller_does_not_reuse_a_drawn_sequence(self) -> None:
        self.assertEqual(self.poll("", 1)["current"]["seq"], 2)
        self.assertEqual(self.poll("", 1)["current"]["seq"], 2)

    def test_success_heartbeat_requires_progress(self) -> None:
        success = self.state / "display-last-success.json"
        first = self.poll()["current"]
        self.assertTrue((self.state / "display-last-fetch.json").is_file())
        self.assertFalse(success.exists())
        self.poll(first["sha256"])
        self.assertTrue(success.is_file())
        # Still showing the first plate: the second one never arrived.
        success.unlink()
        self.poll(first["sha256"])
        self.assertFalse(success.exists())

    def test_unchanged_plate_records_success(self) -> None:
        self.write_catalog(1)
        sha256 = self.poll()["current"]["sha256"]
        self.poll(sha256)
        (self.state / "display-last-success.json").unlink()
        self.assertEqual(self.poll(sha256), {"schema": 1, "unchanged": True})
        self.assertTrue((self.state / "display-last-success.json").is_file())

    def test_browsing_back_does_not_undo_acknowledgement(self) -> None:
        first = self.poll()["current"]["sha256"]
        second = self.poll(first)["current"]["seq"]

        self.assertEqual(self.poll(first, second)["current"]["taxon"], 3)

    def test_repeat_offer_needs_its_own_acknowledgement(self) -> None:
        first = self.poll()["current"]
        second = self.poll(first["sha256"], first["seq"])["current"]
        self.write_catalog(1, 2, 3, detections={2: "2026-07-11T00:00:00+00:00"})
        repeat = self.poll(first["sha256"], second["seq"])["current"]
        self.assertEqual((repeat["taxon"], repeat["sha256"]), (2, second["sha256"]))
        self.assertNotEqual(repeat["seq"], second["seq"])
        (self.state / "display-last-success.json").unlink()

        # The redraw failed: panel unknown, last drawn offer is the old one.
        self.assertEqual(self.poll("", second["seq"])["current"], repeat)
        self.assertFalse((self.state / "display-last-success.json").exists())

    def test_interrupted_acknowledgement_recovers(self) -> None:
        first = self.poll()["current"]
        micro = self.state / "micro"
        # Crash after the state move but before the offer record is cleared.
        (micro / "offered-state.json").replace(micro / "state.json")

        self.assertEqual(self.poll(first["sha256"])["current"]["taxon"], 2)

    def test_rejects_bad_requests(self) -> None:
        self.assertEqual(self.get("/v1/micro/manifest?last=xyz")[0], 400)
        self.assertEqual(self.get("/v1/micro/manifest?drawn=xyz")[0], 400)
        origin = {"Origin": "http://evil.example"}
        self.assertEqual(self.get("/v1/micro/manifest", origin)[0], 403)
        for path in ("999", "../state.json", "-1", ""):
            self.assertEqual(self.get(f"/v1/micro/frame/{path}")[0], 404)

    def test_missing_catalog_and_corrupt_asset_are_unavailable(self) -> None:
        (self.root / "species/1-bird-1/display.png").write_bytes(b"corrupt")
        self.assertEqual(self.get("/v1/micro/manifest")[0], 503)
        (self.state / "active-catalog.json").unlink()
        self.assertEqual(self.get("/v1/micro/manifest")[0], 503)
