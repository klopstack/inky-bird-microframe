# mypy: ignore-errors
"""Regenerate the inky-derived checksum used by tests/test_micro_pack.py.

Run from station/controller (Pillow must match uv.lock):
  uv run --no-project --with numpy --with pillow==12.3.0 \
    python tests/golden/make_golden.py ../../reference/inky
"""

import hashlib
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

sys.path[:0] = [sys.argv[1], str(Path(__file__).parent)]
for name in ("gpiod", "gpiod.line", "gpiodevice", "smbus2", "spidev"):
    sys.modules[name] = MagicMock()
package = types.ModuleType("inky")
package.__path__ = [str(Path(sys.argv[1]) / "inky")]
sys.modules["inky"] = package

from fixture import make_image  # noqa: E402
from inky import eeprom, inky_el133uf1  # noqa: E402

eeprom.read_eeprom = lambda i2c_bus=None: None
halves = []


class Capture(inky_el133uf1.Inky):
    def _update(self, buf_a, buf_b):
        halves.extend((bytes(buf_a), bytes(buf_b)))


panel = Capture()
panel.set_image(make_image())
panel.show()
frame = b"".join(halves)
print(len(frame), hashlib.sha256(frame).hexdigest())
