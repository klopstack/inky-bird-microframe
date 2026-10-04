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
     SPI/GPIO → Arduino SPI2 + `gpio*`/LEDControl; PSRAM (8 MB OPI) or a
     streaming DTM reader straight off LittleFS; XIAO pin map (below);
     no EEPROM anywhere (Pico build has none either); `printf` →
     Serial/UART logging.
  7. Optimisations only after M5, each as a separate A/B-verified commit.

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

| Function | XIAO pin (GPIO) | notes                          |
| -------- | --------------- | ------------------------------ |
| SCLK     | G12?            | SPI2, 10 MHz                   |
| MOSI     | G11?            | SPI2                           |
| CS0      | G10?            | left half (cols 0–599)         |
| CS1      | G9?             | right half (cols 600–1199)     |
| DC       | G8?             | command/data                   |
| RESET    | G7?             |                                |
| BUSY     | G5?             | input, internal pull-up        |
| BTN_PREV / NEXT / MENU | G1–G3? | input pull-down, wake sources  |
| (5 V sense / fuel gauge) | —        | deferred                       |

*(Question marks are deliberate: confirm against the XIAO ESP32-S3 pinout at
M1, avoiding strapping/boot pins (G0/G3/G19/G20 etc.). The electrical contract
on the PIM774 40-pin side is unchanged from the reference builds — only the
ESP GPIOs differ.)*
