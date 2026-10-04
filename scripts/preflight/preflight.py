#!/usr/bin/env python3
"""PIM774 (EL133UF1 Spectra 6) pre-flight — M1 XIAO-free slice.

Runs on the reference Pi with the panel strapped to the 40-pin header
(production strap: RST=27 BUSY=17 DC=22 MOSI=10 SCLK=11 CS0=26 CS1=16).
Driver under test: inky-python as installed by pip — the port arbiter
(reference/inky/inky/inky_el133uf1.py in the project repo).

Subcommands:
  detect   verify panel auto-detection + dual spidev presence
  test     striped 6-colour test pattern, full refresh timed
  power    like test, with PHASE markers for correlating meter readings
  blank    full-white safe rest frame

Phase markers are ALL CAPS on their own line so they stand out in a
captured log when lining up current readings.
"""
import os
import sys
import time
from datetime import datetime


def _ensure_pillow_visible() -> None:
    """Re-exec under the sibling .venv if PIL is missing from *this*
    interpreter. Makes `python3 preflight.py` work even when launched
    with the system Python, as long as the venv created by install.sh
    sits next to this script (or in the CWD)."""
    try:
        import PIL  # noqa: F401
        return
    except ImportError:
        pass
    here = os.path.dirname(os.path.abspath(__file__))
    self_real = os.path.realpath(sys.executable)
    for cand in (os.path.join(here, ".venv", "bin", "python"),
                 os.path.join(os.getcwd(), ".venv", "bin", "python")):
        if os.path.realpath(cand) != self_real and os.access(cand, os.X_OK):
            sys.stderr.write(f"note: PIL missing in {sys.executable}; "
                             f"re-execing via {cand}\n")
            os.execv(cand, [cand, os.path.abspath(__file__)] + sys.argv[1:])
    sys.stderr.write(
        "ERROR: PIL (pillow) is not visible to %s and no local .venv was "
        "found. Create one here: python3 -m venv .venv && "
        ".venv/bin/python -m pip install inky pillow gpiod\n" % sys.executable)
    sys.exit(1)


_ensure_pillow_visible()

from PIL import Image, ImageDraw

# Module codes for the Spectra 6 palette (inky-python): 0 black, 1 white,
# 2 yellow, 3 red, 5 blue, 6 green. Canonical saturated RGB per code.
CODES = [0, 1, 2, 3, 5, 6]
RGB = {
    0: (0, 0, 0),
    1: (255, 255, 255),
    2: (255, 255, 0),
    3: (255, 0, 0),
    5: (0, 0, 255),
    6: (0, 255, 0),
}


def stamp(msg):
    print(f"{datetime.now().isoformat(timespec='seconds')}  {msg}", flush=True)


def open_panel():
    """Try EEPROM auto-detect; on failure fall back to MANUAL init of the
    EL133UF1 with the production strap (the driver's own defaults:
    CS0=26, CS1=16, DC=22, RST=27, BUSY=17, colour multi, 1600x1200).
    Boards without a Pimoroni ID EEPROM are initialised this way."""
    try:
        from inky import auto
        epaper = auto()
        init_mode = "AUTO (EEPROM on I2C-1 addr 0x50; variants 21/27 per auto.py L44-45 — identical handling)"
    except RuntimeError as exc:
        i2c_up = os.path.exists("/dev/i2c-1")
        print(f"AUTO_DETECT_FAILED: {exc}", file=sys.stderr)
        if not i2c_up:
            print("DIAG: /dev/i2c-1 absent — that is the EEPROM probe bus "
                  "(inky eeprom.py: SMBus(1) @0x50). Check: boot config has "
                  "'dtoverlay=i2c1', and `sudo modprobe i2c-dev` gives the "
                  "char node (./install.sh sets both up).",
                  file=sys.stderr)
        else:
            print("DIAG: /dev/i2c-1 is up but nothing answers at EEPROM addr 0x50 — "
                  "this board likely has no Pimoroni ID EEPROM (variant 21 for "
                  "this panel). Manual init is the supported path; "
                  "(optional) `i2cdetect -y 1` settles it.",
                  file=sys.stderr)
        from inky.inky_el133uf1 import Inky as InkyEl133Uf1
        epaper = InkyEl133Uf1(resolution=(1600, 1200))
        init_mode = "MANUAL (InkyEl133Uf1, strap 26/16/22/27/17)"

    ee = getattr(epaper, "eeprom", None)
    if ee is not None:
        try:
            print(f"EEPROM variant {ee.display_variant} ({ee.get_variant()})", flush=True)
        except Exception:
            pass
    w, h = epaper.width, epaper.height
    dims = sorted((w, h))
    print(f"INIT {init_mode}", flush=True)
    print(f"MODEL {getattr(epaper, 'panel_type', '?')!r} RES {(w, h)}", flush=True)
    if dims != [1200, 1600]:
        print("WARN: expected the 13.3\" 1600x1200 panel — verify you have the PIM774",
              file=sys.stderr)
    return epaper, w, h


def _boot_config_lines():
    for p in ("/boot/firmware/config.txt", "/boot/config.txt"):
        if os.path.exists(p):
            try:
                with open(p, encoding="utf-8", errors="replace") as fh:
                    return [ln.strip() for ln in fh if ln.strip()], p
            except OSError:
                return [], p
    return None, None


def check_drivers():
    """Assert the grounded 13.3\" driver contract (all citations:
    reference/inky/inky/inky_el133uf1.py unless noted):
    - ONE spidev device: bus 0, channel 0 → /dev/spidev0.0
      (L172-174, L222-227: _spi_bus.open(0, cs_channel), channel 0)
    - both chip selects run as SOFTWARE CS via gpiod on GPIO26/16
      (L200-209: check_pins_available + line_offset_from_id) — so the
      strap GPIOs are verified by the panel CONSTRUCTOR ITSELF, which
      open_panel() already ran; no duplicate gpiod probing here.
    - /dev/spidev0.1 is deliberately NOT part of this contract.
    - EEPROM probe bus is I2C bus 1 (eeprom.py: SMBus(1) @0x50)."""
    ok = os.path.exists("/dev/spidev0.0")
    stamp(f"SPIDEV /dev/spidev0.0 {'PRESENT' if ok else 'MISSING'} "
          "(sole spidev device the 13.3\" driver opens)")

    if not ok:
        lines, cfgpath = _boot_config_lines()
        lines = lines or []
        if "dtparam=spi=on" not in lines:
            stamp(f"HINT: {cfgpath} lacks dtparam=spi=on — re-run ./install.sh, reboot")
        else:
            stamp("HINT: SPI is configured but the node is absent — "
                  "`dmesg | grep -i spi` after a full reboot")

    if not os.path.exists("/dev/i2c-1"):
        lines, _ = _boot_config_lines()
        if (lines or []) and ("dtoverlay=i2c1" in lines
                              or "dtparam=i2c_arm=on" in lines):
            stamp("NOTE: i2c is configured but /dev/i2c-1 absent — "
                  "`sudo modprobe i2c-dev` (or reboot after ./install.sh)")
        else:
            stamp("NOTE: i2c overlays not configured — EEPROM auto-detect is "
                  "blind until ./install.sh + reboot; manual init is unaffected")
    return ok


def test_pattern(w, h):
    """Vertical stripes, one per palette colour, with the code numeral."""
    img = Image.new("RGB", (w, h), RGB[1])
    draw = ImageDraw.Draw(img)
    n = len(CODES)
    bw = w // n
    font = None
    for fp in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
               "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"):
        if os.path.exists(fp):
            try:
                from PIL import ImageFont
                font = ImageFont.truetype(fp, int(h * 0.22))
                break
            except OSError:
                pass
    for i, code in enumerate(CODES):
        x0 = i * bw
        x1 = w if i == n - 1 else (i + 1) * bw
        draw.rectangle([x0, 0, x1, h], fill=RGB[code])
        fg = RGB[1] if code in (0, 3, 5) else RGB[0]  # readable contrast
        label = str(code)
        draw.text(((x0 + x1) / 2, h * 0.42), label, fill=fg, font=font, anchor="mm")
    return img


def render(epaper, img, label, phases=False):
    """Full refresh. set_image is called with CANONICAL defaults
    (saturation=0.5; Floyd–Steinberg dither is applied internally —
    inky_el133uf1.py L361-399; there is NO dither parameter).
    Flat stripes quantise deterministically to their nearest palette
    entry; the numerals keep the bands unambiguous regardless."""
    epaper.set_image(img)
    if phases:
        stamp("PHASE IDLE — steady reading now (meter settle ~3 s)")
        time.sleep(5)
        stamp("PHASE REFRESH START")
    t0 = time.monotonic()
    epaper.show()
    dt = time.monotonic() - t0
    if phases:
        stamp(f"PHASE REFRESH END elapsed={dt:.2f}s")
    stamp(f"REFRESH [{label}] done in {dt:.2f} s (busy-wait upper bound ~65 s by driver design)")
    return dt


def main(argv):
    cmd = argv[0] if argv else "help"
    if cmd == "detect":
        epaper, _, _ = open_panel()
        del epaper
        ok = check_drivers()
        stamp("DETECT_OK" if ok else "DETECT_FAIL")
        return 0 if ok else 1

    if cmd in ("test", "power", "blank"):
        epaper, w, h = open_panel()
        check_drivers()
        if cmd == "blank":
            img = Image.new("RGB", (w, h), RGB[1])
            render(epaper, img, "BLANK")
        elif cmd == "test":
            render(epaper, test_pattern(w, h), "TEST STRIPES")
        else:
            render(epaper, test_pattern(w, h), "POWER RUN", phases=True)
        return 0

    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
