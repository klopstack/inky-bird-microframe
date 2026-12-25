"""Request-driven display cycle for the battery microframe.

Owned code (patch 3, D-018, D-030). Each manifest poll runs one cycle. The frame
sends the checksum of the plate on its panel (``last``) and the sequence number of
the last offer it drew (``drawn``), which still holds after someone browses
stored plates.
Rotation state is committed once the frame reports the offered plate, so a
failed download or refresh is offered again rather than skipped.
"""

from __future__ import annotations

import hashlib
import json
import random
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, replace
from pathlib import Path

from .catalog import CatalogEntry
from .config import DisplayNodeConfig, RotationMode
from .display_node import (
    DisplaySelection,
    DisplayState,
    _latest_unseen_detection,
    _read_state,
    _write_state,
    exclusive_display_cycle_lock,
    parse_catalog_entries,
    select_display_entry,
)
from .errors import CatalogError
from .http import write_bytes_atomic, write_json_atomic
from .images import HARDWARE_SIZE
from .micro_pack import FRAME_BYTES, pack_display_image

RecordEvent = Callable[[str, str], bool]


@dataclass(frozen=True)
class Offer:
    seq: int
    frame_sha256: str
    display_sha256: str
    taxon_id: int
    title: str

    def manifest(self) -> dict[str, object]:
        return {
            "schema": 1,
            "unchanged": False,
            "current": {
                "seq": self.seq,
                "sha256": self.frame_sha256,
                "bytes": FRAME_BYTES,
                "kind": "plate",
                "title": self.title,
                "taxon": self.taxon_id,
            },
        }


def _with_cooldown(
    state: DisplayState, entries: list[CatalogEntry]
) -> tuple[DisplayState, list[CatalogEntry]]:
    """Keep a bird back until half of the others have been shown since its turn.

    The frame polls often enough that common birds, heard every few minutes,
    would otherwise keep going first. A detection moves a bird up again only after
    this cooldown, and a finished round restarts with the birds shown longest ago.
    """

    active = {entry.taxon_id for entry in entries}
    # In order of the last showing: a bird can be shown twice in one round.
    seen = [t for t in state.shuffle_bag_seen if t in active and t != state.last_taxon_id]
    if state.last_taxon_id in active:
        seen.append(state.last_taxon_id)
    cooldown = len(active) // 2
    waiting = [t for t in state.shuffle_bag_remaining if t in active and t not in seen]
    if cooldown and len(seen) == len(active):
        waiting = seen[:-cooldown]
        random.SystemRandom().shuffle(waiting)
        seen = seen[-cooldown:]
    resting = set(seen[-cooldown:]) if cooldown else set()
    return replace(
        state, shuffle_bag_remaining=tuple(waiting), shuffle_bag_seen=tuple(seen)
    ), [
        replace(entry, latest_detection_at=None) if entry.taxon_id in resting else entry
        for entry in entries
    ]


class MicroNode:
    def __init__(self, config: DisplayNodeConfig, catalog_dir: Path, state_dir: Path) -> None:
        self.config = config
        self.catalog_dir = catalog_dir
        self.state_dir = state_dir
        self.state_path = state_dir / "state.json"
        # Rotation state that takes effect when the offer is acknowledged.
        self.offered_state_path = state_dir / "offered-state.json"
        self.offer_path = state_dir / "offer.json"

    def _frame_path(self, seq: int) -> Path:
        return self.state_dir / f"frame-{seq}.bin"

    def _read_offer(self) -> tuple[int, Offer | None]:
        """Return the last used sequence number and the outstanding offer."""

        if not self.offer_path.is_file():
            return 0, None
        try:
            raw = json.loads(self.offer_path.read_text(encoding="utf-8"))
            seq = raw["seq"]
            if not isinstance(seq, int) or isinstance(seq, bool) or seq < 0:
                raise ValueError("invalid sequence")
            pending = raw["pending"]
            offer = None if pending is None else Offer(seq=seq, **pending)
        except (KeyError, TypeError, ValueError) as exc:
            raise CatalogError(f"Invalid microframe state: {self.offer_path}") from exc
        # The offered state is moved into place first when an offer is
        # acknowledged, so its absence means the offer is already spent.
        if offer is not None and not self.offered_state_path.is_file():
            offer = None
        return seq, offer

    def _write_offer(self, seq: int, offer: Offer | None) -> None:
        pending = (
            None
            if offer is None
            else {
                "frame_sha256": offer.frame_sha256,
                "display_sha256": offer.display_sha256,
                "taxon_id": offer.taxon_id,
                "title": offer.title,
            }
        )
        write_json_atomic(self.offer_path, {"schema_version": 1, "seq": seq, "pending": pending})

    def _write_selection(self, path: Path, selection: DisplaySelection) -> None:
        _write_state(
            path,
            selected=selection.selected,
            next_index=selection.following_index,
            shuffle_remaining=selection.shuffle_remaining,
            shuffle_bag_remaining=selection.shuffle_bag_remaining,
            shuffle_bag_seen=selection.shuffle_bag_seen,
            last_sha256=selection.selected.display_sha256,
            last_prioritized_detection_at=selection.prioritized_at,
            prioritized_detection_taxa=selection.prioritized_taxa,
            last_display_size=HARDWARE_SIZE,
        )

    def _pack(self, entry: CatalogEntry) -> bytes:
        image_bytes = (self.catalog_dir / entry.display_path).read_bytes()
        if hashlib.sha256(image_bytes).hexdigest() != entry.display_sha256:
            raise CatalogError(f"Display asset checksum mismatch for {entry.common_name}")
        return pack_display_image(image_bytes)

    def manifest(
        self, catalog: object, last: str, drawn: int, record: RecordEvent
    ) -> dict[str, object]:
        """Run one cycle for a frame reporting ``last`` and ``drawn``."""

        with exclusive_display_cycle_lock(self.state_dir):
            state = _read_state(self.state_path)
            seq, offer = self._read_offer()
            entries = parse_catalog_entries(catalog)
            record("display-last-fetch.json", "fetched_at")

            if offer is not None and (offer.seq == drawn or offer.frame_sha256 == last):
                # Success means progress: a frame that keeps polling but cannot
                # download or draw must still go stale.
                record("display-last-success.json", "succeeded_at")
                self.offered_state_path.replace(self.state_path)
                self._write_offer(seq, None)
                self._frame_path(seq).unlink(missing_ok=True)
                state = _read_state(self.state_path)
                offer = None

            if self.config.rotation_mode is RotationMode.SHUFFLE_BAG:
                state, entries = _with_cooldown(state, entries)
            priority = (
                _latest_unseen_detection(
                    entries, state.last_prioritized_detection_at, state.prioritized_detection_taxa
                )
                if self.config.prioritize_latest_detection
                else None
            )
            if offer is not None and self._still_valid(offer, entries, priority):
                return offer.manifest()

            selection = select_display_entry(state, entries, self.config)
            selected = selection.selected
            frame = self._pack(selected)
            frame_sha256 = hashlib.sha256(frame).hexdigest()
            if frame_sha256 == last:
                self._write_selection(self.state_path, selection)
                self._write_offer(seq, None)
                record("display-last-success.json", "succeeded_at")
                return {"schema": 1, "unchanged": True}

            new_offer = Offer(
                # Stay ahead of the frame if this state directory was reset.
                seq=max(seq, drawn) + 1,
                frame_sha256=frame_sha256,
                display_sha256=selected.display_sha256,
                taxon_id=selected.taxon_id,
                title=selected.common_name,
            )
            write_bytes_atomic(self._frame_path(new_offer.seq), frame)
            # Retire the old offer before its state file is overwritten.
            self._write_offer(new_offer.seq, None)
            self._write_selection(self.offered_state_path, selection)
            self._write_offer(new_offer.seq, new_offer)
            for stale in self.state_dir.glob("frame-*.bin"):
                if stale != self._frame_path(new_offer.seq):
                    with suppress(OSError):
                        stale.unlink()
            return new_offer.manifest()

    def _still_valid(
        self, offer: Offer, entries: list[CatalogEntry], priority: CatalogEntry | None
    ) -> bool:
        if priority is not None and priority.taxon_id != offer.taxon_id:
            return False
        return self._frame_path(offer.seq).is_file() and any(
            entry.taxon_id == offer.taxon_id and entry.display_sha256 == offer.display_sha256
            for entry in entries
        )

    def frame(self, seq: int) -> tuple[bytes, str] | None:
        """Return the offered frame and its checksum, or None when not offered."""

        try:
            body = self._frame_path(seq).read_bytes()
        except OSError:
            return None
        return body, hashlib.sha256(body).hexdigest()
