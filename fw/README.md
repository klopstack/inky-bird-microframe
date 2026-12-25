# fw/ — microframe firmware (XIAO ESP32-S3)

The display side (D-018): **drives the display** (faithful port of the
EL133UF1 panel logic) and **reads what the controller provides**
(`/v1/micro/*`). No selection logic, no catalog state — a disciplined client.

An ESPHome external component on ESP-IDF (D-031): `../components/microframe/`,
at the repository root where ESPHome looks for it, plus the device config
`microframe.yaml`.
Driver code stays C so the port remains 1:1 diffable against the base text.

## Port base, arbiter, contract (D-019)

- **Base text**: `reference/el133-pico-driver` — dmellok's Pico C driver,
  audited line-by-line against the canonical driver (audit summary in
  `docs/DECISIONS.md`; full concordance table in
  `docs/hardware/el133-concordance.md`, produced at M1 before first flash).
- **Licence (D-019, resolved: vendor + adapt)**: this firmware is
  **AGPL-3.0-or-later**. Base files land in `../components/microframe/` with their original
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
     calls become the ESP-IDF calls in `idf_hal.h` and `spi_master`, so the
     driver files stay pure C and diffable against the base text; XIAO pin map
     (below); no EEPROM anywhere (Pico build has none either); `printf` →
     `ets_printf`.
  7. Optimisations only after M5, each as a separate A/B-verified commit.

## Files

| File (`../components/microframe/`) | What |
| --- | --- |
| `__init__.py` | ESPHome config schema, flash partition |
| `microframe.{h,cpp}` | wake dispatch and the poll / report / draw / sleep cycle |
| `net.{h,cpp}` | manifest and plate download |
| `ring.{h,cpp}`, `ring_logic.h` | last four plates in raw flash slots, SHA-256 checked before every draw |
| `power.{h,cpp}` | pin state across deep sleep, button wake |
| `el133.{c,h}`, `epd_io.{c,h}`, `idf_hal.h` | the panel driver |
| `test_patterns.{h,cpp}` | the stripes parity pattern |

Checks that need no hardware: `test/ring_logic_test.cpp` (build line at the top
of the file, run from the repository root) and `../scripts/conformance/check_init_conform.py` (21 init
commands against inky and the base; re-run after any init-sequence edit).

## Install

1. In Home Assistant create a toggle helper, `input_boolean.bird_frame_stay_awake`.
   For adjustable quiet hours also create a toggle
   `input_boolean.bird_frame_quiet_hours` (switched on) and two time-only date/time
   helpers, `input_datetime.bird_frame_quiet_start` and `input_datetime.bird_frame_quiet_end`.
2. Create a device in ESPHome from `microframe.yaml`. It fetches the component
   from this repository. For a local checkout, use `source: {type: local, path: <checkout>/components}`.
3. In `secrets.yaml` set `wifi_ssid`, `wifi_password`, `microframe_api_key`
   (32 random bytes in base64: `openssl rand -base64 32`) and
   `microframe_ap_password` (8 characters or more).
4. The first install must be over USB, because the flash layout is new. Later
   ones go over Wi-Fi.
5. Add the device in Home Assistant when it is discovered.

If the board does not show up on USB, hold BOOT, tap RESET, release BOOT.

## Behaviour

**Timer wake:** connect, ask the controller, download only if the plate is new,
wait up to 10 s for Home Assistant, radio off, draw, sleep. After three failed
polls in a row the interval doubles, up to 4 h; the panel keeps its last plate.

**RESET or power-on:** the same, then the frame stays up for 3 min (10 min while
Wi-Fi has never connected). If Wi-Fi cannot connect, the hotspot "Bird Frame
Setup" opens after about 90 s.

**Buttons** (they also wake the frame): A newer stored plate, D older, C newest,
B check now. A, C and D leave the radio off when they wake the frame. Presses
during a cycle are ignored.

**Plugged into a computer:** the frame stays awake and keeps polling. A plain USB
charger does not count; there it sleeps as on battery.

**Updating over Wi-Fi:** turn on the stay-awake helper; the frame obeys it at its
next check. Or press RESET and install within 3 min. Turn the helper off again
afterwards. Do not press RESET in the first minute after an update: ESPHome then
goes back to the previous version. The frame also goes back to sleep 10 min after losing Home Assistant.

**During a redraw** the radio is off, so an awake frame drops out of Home
Assistant for about 40 s. On a computer's USB port the radio stays on
(if the port drops out mid-redraw, the radio goes off until the redraw ends). A restart or
update requested during a redraw waits for it to finish.

**After an interrupted cycle** (power loss, crash, hang) the frame stays up for
15 s with the radio off, then waits one full interval, so a weak battery cannot
cause a redraw loop. On a computer's USB port it turns the radio back on after those
15 s instead of sleeping. RESET in the middle of a cycle counts as one: press it a
second time for a normal start.

**Poll interval** can be changed in Home Assistant while the frame is awake. It
must match `rotation_minutes` in `station/deploy/config.toml`.

**Quiet hours** (22:00 to 06:00 by default): a check that would fall between these
times waits for their end. The buttons still work. The frame reads the helpers at
every check, so a change made during quiet hours takes effect after they end, or
after a press of B. The same start and end means no quiet hours. The time of day
comes from Home Assistant; after a RESET the frame keeps no quiet hours until it
has been in contact.

Not built: on-panel menu, battery level (no spare ADC pad).

## Pin map (corrected 2026-12-23, D-029)

Single source of truth: `../components/microframe/epd_io.h`. The 2026-11-03 map was wrong on both
ends and must not be wired. **PIM774 pins below are physical positions on the
40-pin header** (standard Raspberry Pi numbering, pin 1 = 3V3 corner).

| Function | XIAO pad (GPIO) | PIM774 physical pin | BCM |
| -------- | --------------- | ------------------- | --- |
| 3V3      | `3V3`           | 1 (17 is the same net) | - |
| GND      | `GND`           | 6 (or 9/14/20/25/30/34/39) | - |
| SCLK     | D8 (7)          | 23 | 11 |
| MOSI     | D10 (9)         | 19 | 10 |
| CS0 (left)  | D4 (5)       | 37 | 26 |
| CS1 (right) | D5 (6)       | 36 | 16 |
| DC       | D6 (43)         | 15 | 22 |
| RESET    | D7 (44)         | 13 | 27 |
| BUSY     | D9 (8)          | 11 | 17 |
| BTN_NEXT (SWA) | D0 (1)    | 29 | 5  |
| BTN_MENU (SWB) | D1 (2)    | 31 | 6  |
| BTN_BACK (SWC) | D2 (3)    | 22 | 25 |
| BTN_PREV (SWD) | D3 (4)    | 18 | 24 |

**Orientation:** a socket seen from its open face is mirrored left-to-right
compared with the usual Raspberry Pi pin-header drawing, so odd and even
columns swap. Before applying power, prove pin 1 with a meter (panel
unpowered): 6/9/14/20/25/30/34/39 all beep together (GND), 1 and 17 beep
together (3V3), and 1 does not beep to 2 or to GND.

Never connect PIM774 pins 2/4 (5 V). Fit >= 100 uF across panel 3V3/GND.
All 11 XIAO signal pads are used. The buttons sit on RTC-capable GPIO1-4 so
they can wake the chip from deep sleep.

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
status LED forwarded to G11 (PIM774 physical pin 33, BCM13; carrier-era only —
XIAO does not break out G11; D-023 final map) + future board-generation (N16R8
SuperMini, if procurable — pin map already module-agnostic). **Kill-points: M2** — deep-sleep
measurement and station RSSI (PCB-antenna QC reputation); failure →
retain the XIAO (owned, zero migration cost). Stock-partition note:
the flash layout needs a rewrite for 4 MB at migration (NVS 24K + otadata +
~1.5 MB app + ~2.4 MB littleFS). Map below avoids 33–40 and is
module-agnostic (valid for FH4R2 and any N16R8).

> **The "PIM774 pin" column below holds BCM numbers, not physical header
> pins (D-029). Use the physical pins from the table above.**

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
3V3 pad → PIM774 pin 1, GND → 6, battery on the board's B+/B− pads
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
