#!/usr/bin/env bash
# PIM774 pre-flight on the reference Pi (M1, XIAO-free slice).
#
# The EL133UF1 (Inky Impression 13.3" Spectra 6) drives TWO SPI chip
# selects: /dev/spidev0.0 (cols 0-599) and /dev/spidev0.1 (cols 600-1199).
# inky-python expects the `spi0-0cs` overlay, which enables CE1 in
# addition to CE0. We enable plain SPI plus that overlay, idempotently.
# I2C too: inky's auto() probes the board-ID EEPROM on **I2C bus 1**
# (/dev/i2c-1, SMBus(1)) @0x50 — Pimoroni's canonical config uses
# `dtoverlay=i2c1`. `dtparam=i2c_arm=on` is the 2711 ARM-i2c controller
# (the line raspi-config do_i2c writes). /dev/i2c-N char nodes further
# need the i2c-dev module — load it persistently (see below).
# preflight.py falls back to manual init when the board has no EEPROM.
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

# config.txt supports board-specific [cm4]/[cm5]/[pi5] sections: lines AFTER
# the first section header apply only to that board. A blind append to EOF
# therefore silently does nothing on a 4B. Insert into the GLOBAL zone
# (above the first section header) instead. Tolerates trailing whitespace
# and finds existing copies anywhere in the file.
insert_global() {
  local line="$1"
  grep -qiE "^${line}[[:space:]]*$" "$cfg" && return 0
  local first
  first=$(grep -n '^\[' "$cfg" | head -1 | cut -d: -f1 || true)
  if [ -n "$first" ]; then
    sudo sed -i "${first}i ${line}" "$cfg"
  else
    echo "$line" | sudo tee -a "$cfg" >/dev/null
  fi
  echo "inserted (global zone): $line"
}

insert_global 'dtparam=spi=on'
insert_global 'dtparam=i2c_arm=on'
insert_global 'dtoverlay=i2c1'
insert_global 'dtoverlay=spi0-0cs'
echo "updated: $cfg"

# i2c-dev creates the /dev/i2c-N char nodes; persist it (EEPROM probe
# needs /dev/i2c-1 to exist)
echo 'i2c-dev' | sudo tee /etc/modules-load.d/i2c-dev.conf >/dev/null
echo "persisted: /etc/modules-load.d/i2c-dev.conf (i2c-dev module)"
echo
echo "NEXT:"
echo "  sudo reboot"
echo "  cd <this dir>"
echo "  python3 -m venv .venv && .venv/bin/python -m pip install -U pip inky pillow numpy gpiod"
echo "  .venv/bin/python preflight.py detect     (bare 'python3 preflight.py' also works)"
echo "LATER (when validation is done): ./remove.sh [--purge-venv]"
