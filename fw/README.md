# fw/ — microframe firmware (XIAO ESP32-S3)

The display side (D-018): **drives the display** (faithful 1:1 port of
`inky_el133uf1.py`) and **reads what the controller provides**
(`/v1/micro/*`). No selection logic, no catalog state — a disciplined client.

Started at **M1**. PlatformIO + Arduino core (ESP-IDF primitives via Arduino:
deep sleep, ULP coproc, LittleFS, esp_http_client, NTP via `time`/lwip).

## Planned layout

```
fw/
  platformio.ini            ; board: esp32-s3-dev (override pins), monitor 115200
  partitions.csv            ; nvs 24K, otadata, single app slot ~4MB, littlefs ~3.8MB
  src/
    main.cpp                ; startup, boot-cause dispatch (timer/button/reset)
    el133.h / el133.cpp     ; THE PORT — 1:1 from reference/inky/inky/inky_el133uf1.py
    scheduler.cpp           ; ULP wake, wall-clock anchoring, NTP re-sync, backoff
    buttons.cpp             ; GPIO wake, debounce, prev/next/long-press-menu
    ring.cpp                ; LittleFS image ring + NVS index (seq, sha, meta)
    net.cpp                 ; WiFi, manifest poll, framed download, SHA-256 verify
    settings.cpp            ; NVS keys, menu persistence
    menu.cpp                ; long-press menu (rendered straight to panel)
    test_patterns.cpp       ; M1 bring-up patterns (compare vs inky on Pi)
  test/                     ; host-unit tests for packing/indexing pure logic
  tools/                    ; image→bin packer for M1 manual testing (mirrors station packer)
```

## Port contract (binding)

`el133.cpp` translates `reference/inky/inky/inky_el133uf1.py` (rev per
`reference/SNAPSHOT.md`) line-by-line. Rules:

1. Every non-obvious constant carries a comment citing the Python line
   (`// ref: inky_el133uf1.py:L238 ANTM @ CS0 [0x00,0x0C,0x0C,0xD9,0xDD,0xDD,0x15,0x15,0x55]`).
2. Timing preserved numerically: 30 ms reset pulse ×2, **300 ms post-D/C
   settle per command**, 0.2 s post-PON/POF busy waits, 65 s refresh wait,
   40 s generic busy wait, 10 MHz SPI.
3. BUSY is **active-low during refresh**: two-phase wait (fall then rise) as
   in `_refresh_wait`; a `POF` must never be issued before refresh-complete
   confirmation (panel fault latch, D-005).
4. CS handling per `cs_sel` mask: assert only selected CS low, deassert both
   after each command transaction.
5. Frame packing byte-identity with `show()` (contract in
   `../docs/architecture.md § Frame buffer format`).
6. No "improvements" — optimisations only after M5, and then as separate,
   A/B-verifiable commits (e.g. dropping pacing, batching).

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
M1, avoiding strapping/boot pins (G0/G3/G19/G20 etc.).)*
