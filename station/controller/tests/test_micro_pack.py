from __future__ import annotations

import hashlib
import io
import sys
import unittest
from pathlib import Path

from PIL import Image

from inky_bird_frame.micro_pack import FRAME_BYTES, pack_display_image

sys.path.insert(0, str(Path(__file__).parent / "golden"))
from fixture import make_image  # noqa: E402

# Produced by Pimoroni's own driver: tests/golden/make_golden.py.
INKY_SHA256 = "54fc6de4fe73f14095b4d587602846257d766ea91b3aafaa99c5c1dd6a84cb1a"


def _png(image: Image.Image) -> bytes:
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


class MicroPackTests(unittest.TestCase):
    def test_matches_inky_byte_for_byte(self) -> None:
        packed = pack_display_image(_png(make_image()))

        self.assertEqual(len(packed), FRAME_BYTES)
        self.assertEqual(hashlib.sha256(packed).hexdigest(), INKY_SHA256)

    def test_rejects_other_sizes(self) -> None:
        with self.assertRaises(ValueError):
            pack_display_image(_png(Image.new("RGB", (1200, 1600))))
