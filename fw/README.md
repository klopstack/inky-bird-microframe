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

XIAO pads D0..D10 are GPIO 1,0,2,3,4,5,6,7,8,9,10 — G11+ is not broken
out, so every signal lives on D0..D10. Frozen 2026-11-03 (M1 stage 2)
against the PIM774 schematic; silkscreen spot-check is the remaining
receipt. Single source of truth: `src/epd_io.h`.

| Function | XIAO pad (GPIO) | PIM774 pin | notes                        |
| -------- | --------------- | ---------- | ---------------------------- |
| SCLK     | D2 (2)          | 11         | GPSPI3 (`HSPI`), 10 MHz      |
| MOSI     | D0 (1)          | 10         | GPSPI3                       |
| CS0      | D10 (10)        | 26         | left half (cols 0–599)       |
| CS1      | D9 (9)          | 16         | right half (cols 600–1199)   |
| DC       | D7 (7)          | 22         | command/data                 |
| RESET    | D6 (6)          | 27         |                              |
| BUSY     | D5 (5)          | 17         | input, internal pull-up      |
| 3 V3 / GND | `3V3` / `GND` pads | 1 / 38 | 3 V3-primary (D-020 reversal); 5 V pin (2) never connected |
| BTN_NEXT (SWA) | D4 (4) | 5 | press→GND, internal pull-up, wake source (MT1 TP) |
| BTN_MENU (SWB) | D3 (3) | 6 | ditto (MT2 TP) — strap pin G3, benign |
| BTN_BACK (SWC) | D1 (0) | 25 | ditto (MT3 TP) — G0 boot strap: internal pull-up keeps normal boot; held at power-on = download mode |
| BTN_PREV (SWD) | D8 (8) | 24 | ditto (MT4 TP) — sacrifices the onboard RGB LED |

*Constraints: no strapping/boot pins (D1=G0, D3=G3; G19/G20 are USB),
D8 avoided (RGB LED), G11+ does not exist on the board. The electrical
contract on the PIM774 40-pin side is unchanged from the reference
builds — only the XIAO pads differ.*

*⚠ Pad budget (closed 2026-11-03): **11/11 pads allocated** — 7 display +
4 buttons (the PIM774's onboard SWA–SWD, owner-assigned: A=next, B=menu,
C=back, D=prev). Cost: the RGB LED (D8) and the use of G0/G3 strap pins
(justifications in the table). **No spare pads remain** — consistent with
the deferred battery fuel gauge (it would have needed an ADC GPIO or I2C);
revisit only if the gauge is promoted.*

*UX note for stage 3: the dedicated menu/back buttons supersede the
D-018 "long-press → menu" scheme — the button handler maps four direct
functions, no long-press needed. **Wake policy (2026-11-03): wake-on-any** —
all four board buttons are deep-sleep EXT1 wake sources (falling edge;
pins 11/12/13/15, non-strap). A press wakes and performs as that press
(walk/exit/menu); there is no dedicated power button — the box has no
power-off, only deep sleep (battery always connected; master disconnect
is the service path).*

## Migration candidate: ESP32-S3 SuperMini (proposed 2026-11-03, not adopted)

Owner proposal; pending order + unit verification. Reference:
espboards.dev/esp32/esp32-s3-super-mini (pinout as published there,
CC BY-NC 4.0 — credit per their licence). **Primary: the stock FH4R2
module** (4 MB flash + 2 MB QSPI PSRAM, ~$5) — the N16R8 variant
couldn't be sourced (2026-11-03). Accepted consequences, agreed
2026-11-03: image ring degrades to ~2 plates (conscious v1 compromise —
offline guarantee preserved, gallery walk is shallow; ring depth is a
future board-generation item, the pin map + PIM774 side are
module-agnostic), app slot 1.5 MB (watch at M3), sleep ~43 µA
vendor-quote (≈ +5% daily energy). **Ring-depth mitigation (owner,
2026-11-03): a future SD card slot** is on the table — SPI-mode SD on
the spare pins (21/18/17/16) needs zero re-pin of display/buttons; an
SDIO/SDMMC slot (PCB era) displaces the four button pins to spares
(10/14/17/18/21). With SD, the 2-plate ring is interim, not
structural; flash stays 4 MB (app/NVS budget unchanged). The carrier
PCB, when it comes, bundles: SD slot + board-mount (M6) + the panel's
status LED forwarded to G11 (PIM774 pin 13; carrier-era only —
XIAO does not break out G11; D-023 final map) + future board-generation (N16R8
SuperMini, if procurable — pin map already module-agnostic). **Kill-points: M2** — deep-sleep
measurement and station RSSI (PCB-antenna QC reputation); failure →
retain the XIAO (owned, zero migration cost). Stock-partition note:
`partitions.csv` rewrites for 4 MB at migration (NVS 24K + otadata +
~1.5 MB app + ~2.4 MB littleFS). Map below avoids 33–40 and is
module-agnostic (valid for FH4R2 and any N16R8).

| Signal | SM pad | GPIO | PIM774 pin |
|--------|--------|------|------------|
| MOSI   | 1      | 1    | 10 |
| CS0    | 2      | 2    | 26 |
| SCLK   | 5      | 5    | 11 |
| CS1    | 6      | 6    | 16 |
| DC     | 7      | 7    | 22 |
| RST    | 8      | 8    | 27 |
| BUSY   | 9      | 9    | 17 |
| BTN next (SWA)  | 11 | 11 | 5  |
| BTN menu (SWB)  | 12 | 12 | 6  |
| BTN back (SWC)  | 13 | 13 | 25 |
| BTN prev (SWD)  | 14 | 14 | 24 |

Excluded: G0/G3 (bootstrap), G4 (JPWDN — low-idle signals must not sit
on it), G33–40 (module flash/PSRAM/JTAG territory), G45 (VDD_SPI strap),
G47/48 (RGB LED + red power LED share 48). G43/44 are the free UART0
TX/RX pads — held in reserve for an optional UART console (Serial on
this board is native USB CDC, 43/44 stay free). Spares: 10, 16, 17, 18,
21. G15 is the prev-button's former home, moved to 14 so the carrier's
32.768 kHz RTC crystal can sit on IO15/16 (XTAL_32K_P/N) — on SuperMini
there is no crystal, so 15 stays a plain spare. Power:
3V3 pad → PIM774 pin 1, GND → 38, battery on the board's B+/B− pads
(charger on-board; `BOOST` pad is the charger BST — untouched).

Adoption checklist (on arrival): (1) module marking N16R8; (2) power
path — runs from cell when present, USB tops up; (3) 3 V3 headroom ≥
~300 mA under refresh; (4) flash/PSRAM build flags per module
(`board_build.flash_size` + `arduino.memory_type`); (5)
`-DARDUINO_USB_CDC_ON_BOOT=1`, monitor on `/dev/ttyACM0`; (6) deep-sleep
quiescent current (vendor quotes ~43 µA — acceptable at ~+5% of the
daily budget, verify at M2); (7) antenna RSSI vs the station Pi (known
QC reputation for backwards/mounted-weak antennas). Then flip the
`epd_io.h` defines + this table + concordance §1.2 in one batch.
