# fw/ — microframe firmware (XIAO ESP32-S3)

The display side (D-018): **drives the display** (faithful port of the
EL133UF1 panel logic) and **reads what the controller provides**
(`/v1/micro/*`). No selection logic, no catalog state — a disciplined client.

Started at **M1**. PlatformIO + Arduino core (ESP-IDF primitives via Arduino:
deep sleep, ULP coproc, LittleFS, esp_http_client, NTP via `time`/lwip).
Driver code stays C so the port remains 1:1 diffable against the base text.

## Port base, arbiter, contract (D-019)

- **Base text**: `reference/el133-pico-driver` — dmellok's Pico C driver,
  audited line-by-line against the canonical driver (audit summary in
  `docs/DECISIONS.md`; full concordance table in
  `docs/hardware/el133-concordance.md`, produced at M1 before first flash).
- **Licence (D-019, resolved: vendor + adapt)**: this firmware is
  **AGPL-3.0-or-later**. Base files land in `src/` with their original
  headers intact; `NOTICE.md` (upstream URL/author/base commit/adaptation
  delta) and `LICENSE-AGPL.txt` ship alongside (M1).
- **Arbiter**: `reference/inky/inky/inky/inky_el133uf1.py` (MIT) — Pimoroni's
  verified sequence wins any value dispute.
- Binding rules:
  1. Every non-obvious constant carries **dual citations**
     (`// ref: el133.c:L50 / inky_el133uf1.py:L238`).
  2. Timings preserved: 300 ms post-D/C settle per command, reset
     1×(30/30) + 300 ms, 300 ms post-PON settle, **65 s** refresh wait
     (raised from the base's 60 s per inky), **10 MHz** SPI mode 0
     (raised from the base's 4 MHz per inky).
  3. BUSY active-low handling and the no-POF-before-rise guard: verbatim.
  4. Per-CS-mask command semantics (CS0 / CS1 / both): verbatim.
  5. Frame path: 960,000-B contract from the packer (shared contract in
     `../docs/architecture.md`); rotate/split per the base's `frame_row`;
     equivalence golden-tested at M1 against inky's captured SPI byte
     stream (mocked SPI on a Pi).
  6. Allowed adaptation surface (everything else is diff noise): pico-sdk
     the arduino-esp32 core's C-linkage HALs (`esp32-hal-spi.h` GPSPI C API +
     `esp32-hal-gpio.h`) so the driver files stay pure C and diffable
     against the base text; PSRAM (8 MB OPI) or a streaming DTM reader
     straight off LittleFS; XIAO pin map (below); no EEPROM anywhere
     (Pico build has none either); `printf` → `ets_printf` in the driver
     (C-safe), `Serial` in the C++ sketch layer.
  7. Optimisations only after M5, each as a separate A/B-verified commit.

## Current state (2026-10-04 — pre-XIAO)

Built and conformance-verified, hardware-free:

- `pio run -e xiao` → **SUCCESS** (headless); image 295 KiB vs 4 MiB slot.
  Stack: platformio `espressif32`, board `seeed_xiao_esp32s3` (fall back to
  `esp32-s3-devkitc-1` if the registry lacks it), arduino-esp32 3.3.7 +
  IDF 5.5-series packages (versions pinned by the platform).
- `src/el133.{c,h}` + `src/epd_io.{c,h}` — the port (pure C, dual-cited);
  `src/test_patterns.{h,cpp}` — the stripes parity pattern; `src/main.cpp`
  — M1 stage 1 (boot cause → render stripes → hold; bench-cadence stopgap
  until the scheduler stage).
- Conformance: `docs/hardware/el133-concordance.md` (every constant/timing,
  three-way citations) + `scripts/conformance/check_init_conform.py`
  (machine-checks all 21 init commands across inky/base/fw — **PASS**;
  re-run after any init-sequence edit).
- Licencing per D-019: `LICENSE-AGPL.txt` + `NOTICE.md` shipped.

Stages: **(1)** driver + transport + patterns, building, conformed — DONE
· **(2)** on the bench: silkscreen pin-map freeze, flash, render the
stripes, judge against `scripts/preflight/baseline-stripes-2026-10-04.jpg`,
close OF-1 with the mocked-SPI golden stream vs inky · **(3)** net / ring /
buttons / settings / scheduler / menu (planned layout below) · **(4)**
deep-sleep duty loop + power measurement per `docs/power-budget.md`.

## Planned layout

```
fw/
  platformio.ini            ; board: esp32-s3 (XIAO pin overrides), monitor 115200
  partitions.csv            ; nvs 24K, otadata, single app slot ~4MB, littlefs ~3.8MB
  src/
    main.cpp                ; startup, boot-cause dispatch (timer/button/reset)
    el133.c / el133.h       ; THE PORT — base: dmellok el133.c, arbiter: inky-python
    epd_io.c / epd_io.h     ; SPI/GPIO transport — base: dmellok epd_io.c, ESP SPI2
    scheduler.cpp           ; ULP wake, wall-clock anchoring, NTP re-sync, backoff
    buttons.cpp             ; GPIO wake, debounce, prev/next/long-press-menu
    ring.cpp                ; LittleFS image ring + NVS index (seq, sha, meta)
    net.cpp                 ; WiFi, manifest poll, framed download, SHA-256 verify
    settings.cpp            ; NVS keys, menu persistence
    menu.cpp                ; long-press menu (rendered straight to panel)
    test_patterns.cpp       ; M1 bring-up patterns (compare vs inky on Pi)
  test/                     ; host-unit tests for packing/indexing pure logic
  tools/                    ; image→bin tester mirroring the controller packer
```

## Pin map (tentative — freeze at M1 against XIAO silkscreen)

The single source of truth is `src/epd_io.h` (TENTATIVE map, frozen at M1
against the silkscreen — stage 2). Current values:

| Function | XIAO pin (GPIO) | notes                          |
| -------- | --------------- | ------------------------------ |
| SCLK     | G12?            | GPSPI3 (`HSPI`), 10 MHz        |
| MOSI     | G11?            | GPSPI3                         |
| CS0      | G10?            | left half (cols 0–599)         |
| CS1      | G9?             | right half (cols 600–1199)     |
| DC       | G7?             | command/data (G8 avoided: RGB LED) |
| RESET    | G6?             |                                |
| BUSY     | G5?             | input, internal pull-up        |
| BTN_PREV / NEXT / MENU | G1–G4? | input pull-down, wake sources  |
| (5 V sense / fuel gauge) | —        | deferred                       |

*(Question marks are deliberate: confirm against the XIAO ESP32-S3 pinout at
M1, avoiding strapping/boot pins (G0/G3/G19/G20 etc.), G8 (RGB LED), and the
octal flash/PSRAM pins. The electrical contract on the PIM774 40-pin side is
unchanged from the reference builds — only the ESP GPIOs differ.)*
