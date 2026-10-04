#!/usr/bin/env bash
# PIM774 pre-flight on the reference Pi (M1, XIAO-free slice).
#
# The EL133UF1 (Inky Impression 13.3" Spectra 6) drives TWO SPI chip
# selects: /dev/spidev0.0 (cols 0-599) and /dev/spidev0.1 (cols 600-1199).
# inky-python expects the `spi0-0cs` overlay, which enables CE1 in
# addition to CE0. We enable plain SPI plus that overlay, idempotently.
# I2C0 is also enabled: inky's auto() probes the board-ID EEPROM on
# I2C0 @0x50 (preflight.py falls back to manual init when the board
# has no such EEPROM).
set -euo pipefail

cfg=""
for c in /boot/firmware/config.txt /boot/config.txt; do
  if [ -f "$c" ]; then cfg="$c"; break; fi
done
[ -n "$cfg" ] || { echo "ERROR: no /boot/firmware/config.txt or /boot/config.txt" >&2; exit 1; }

if [ ! -f "${cfg}.preflight-backup" ]; then
  sudo cp "$cfg" "${cfg}.preflight-backup"
  echo "backup: ${cfg}.preflight-backup (pristine — kept on re-runs)"
else
  echo "keeping existing pristine backup: ${cfg}.preflight-backup"
fi

if ! grep -q '^dtparam=spi=on' "$cfg"; then
  echo 'dtparam=spi=on' | sudo tee -a "$cfg" >/dev/null
fi
if ! grep -Eq '^dtoverlay=spi0-0cs([^a-zA-Z0-9_-].*)?$' "$cfg"; then
  echo 'dtoverlay=spi0-0cs' | sudo tee -a "$cfg" >/dev/null
fi
if ! grep -q '^dtparam=i2c0=on' "$cfg"; then
  echo 'dtparam=i2c0=on' | sudo tee -a "$cfg" >/dev/null
fi
echo "updated: $cfg"
echo
echo "NEXT:"
echo "  sudo reboot"
echo "  cd <this dir>"
echo "  python3 -m venv .venv && .venv/bin/python -m pip install -U pip inky pillow numpy gpiod"
echo "  .venv/bin/python preflight.py detect     (bare 'python3 preflight.py' also works)"
echo "LATER (when validation is done): ./remove.sh [--purge-venv]"
