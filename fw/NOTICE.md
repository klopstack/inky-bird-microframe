# NOTICE — microframe firmware (`fw/`)

License: **AGPL-3.0-or-later** (full text: `LICENSE-AGPL.txt`).

## Adapted from (the "base text", D-019 vendor+adapt)

- `src/el133.c`, `src/el133.h`, `src/epd_io.c`, `src/epd_io.h` — adapted
  from <https://github.com/dmellok/el133-pico-driver> at commit
  `8a1691c6e03dbcb4d7df644f51e66393a8ccdaf8`
  (see `../reference/SNAPSHOT.md`), by dmellok, AGPL-3.0.

  Adaptation surface (D-019; everything else is diff noise):
  - pico-sdk SPI/GPIO → arduino-esp32 C-linkage HALs (`esp32-hal-spi.h`
    GPSPI C API + `esp32-hal-gpio.h`), 4-wire standard SPI; the driver
    files stay pure C (diffable against the base text);
  - Pico GP pin numbers → XIAO ESP32-S3 GPIOs (`src/epd_io.h`);
  - SPI 4 MHz → **10 MHz** and refresh wait 60 s → **65 s** (the Pimoroni
    inky driver is the arbiter — D-019 rule 2);
  - `epd_wait_ready` returns status (0/1) instead of only printing; the
    wait *structure* now follows inky's two-phase `_refresh_wait`
    (await BUSY-LOW assert, then await clear — inky_el133uf1.py L280-304);
  - `printf` → `Serial`;
  - added `el133_show_halves()` for the station packer contract
    (`../docs/architecture.md`, frame-buffer format).

  Constant-by-constant tracing: `../docs/hardware/el133-concordance.md`.

## Arbiter (values, not code)

- Pimoroni `inky`, `inky/inky_el133uf1.py` (MIT),
  <https://github.com/pimoroni/inky> at
  `29e1af86db54dad8c997db544fc5deb3b047d779`. Where base text and inky
  disagree on a value, inky wins (D-019 rule 2).

## Supporting cross-reference (read, not used as base)

- <https://github.com/bortsov5/EL133UF1-13.3inch_e-Paper_E-esp32> at
  `0316eaa28735fbf2d2044ae15db5cb1c89cd8294` — independent ESP32 driver for
  the same panel; confirms 4-wire standard SPI operation and ~20 s repaint.
