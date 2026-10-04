#!/usr/bin/env bash
# Removes the pre-flight SPI/I2C footprint from the reference Pi (inverse
# of install.sh). Persistent footprint after a bring-up session:
#   - four lines in /boot/firmware/config.txt (or /boot/config.txt on
#     older trees): `dtparam=spi=on`, `dtparam=i2c_arm=on`,
#     `dtoverlay=i2c1`, `dtoverlay=spi0-0cs`
#     (legacy `dtparam=i2c0=on` from an earlier revision is also swept)
#   - the backup file `config.txt.preflight-backup` (kept on purpose)
# The inky packages live ONLY in the local .venv (inside the repo clone);
# deleting the clone or the .venv removes them. Nothing is installed
# system-wide.
#
# WARNING: deleting these lines disables SPI (and I2C0) for everyone. Run
# only when the panel is off and nothing else on this Pi uses the SPI bus
# or i2c-0 (skip the i2c line by hand if something does).
set -euo pipefail

cfg=""
for c in /boot/firmware/config.txt /boot/config.txt; do
  if [ -f "$c" ]; then cfg="$c"; break; fi
done
[ -n "$cfg" ] || { echo "ERROR: no /boot/firmware/config.txt or /boot/config.txt" >&2; exit 1; }

pat='^(dtparam=spi=on|dtoverlay=spi0-0cs|dtparam=i2c_arm=on|dtoverlay=i2c1|dtparam=i2c0=on)$'
before=$(grep -cE "$pat" "$cfg" || true)
if [ "$before" = "0" ]; then
  echo "nothing to remove — no pre-flight lines found in $cfg"
  exit 0
fi

sudo sed -i -e "/^dtparam=spi=on$/d" -e "/^dtoverlay=spi0-0cs$/d" \
            -e "/^dtparam=i2c_arm=on$/d" -e "/^dtoverlay=i2c1$/d" \
            -e "/^dtparam=i2c0=on[[:space:]]*$/d" "$cfg"
rm -f /etc/modules-load.d/i2c-dev.conf
after=$(grep -cE "$pat" "$cfg" || true)
echo "removed $((before - after)) line(s) from $cfg"
echo "(backup of the pre-bring-up state: ${cfg}.preflight-backup — kept)"

# optional convenience: drop the throwaway venv
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
if [ -d "${here}/.venv" ]; then
  echo "throwaway venv present at ${here}/.venv"
  if [ "${1:-}" = "--purge-venv" ]; then
    rm -rf "${here}/.venv"
    echo "venv purged"
  else
    echo "re-run as ./remove.sh --purge-venv to delete it (or rm -rf it yourself)"
  fi
fi

echo
echo "NEXT:  sudo reboot"
echo "check: ls /dev/spidev0.*   # should fail (no such devices) after reboot"
