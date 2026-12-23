# Bill of Materials (skeleton — M0)

Prices/availability unchecked. **⚠ verify** items block M1.

## Frame (indoor, battery)

| Qty | Part                                | Notes                                              |
| --- | ----------------------------------- | -------------------------------------------------- |
| 1   | Pimoroni Inky Impression 13.3" PIM774 | the panel board (EL133UF1, Spectra 6)            |
| 1   | Seeed XIAO ESP32-S3 (8 MB OPI PSRAM) | M1 bring-up unit (owned, bench-only)          |
| 1   | Carrier PCB (first-party, D-023)     | ESP32-S3-MINI-1-N8 + TP4056 charge + PIM774 plug-in + SD 4-signal; ~$12/unit all-in |
| 3–4 | 18650/26650 protected, 2500 mAh+    | bank size frozen at M5; 4×2500 working assumption |
| —   | ~~5 V ≥ 3 A boost converter~~       | dropped 2026-11-03 — PIM774 is 3 V3-primary per schematic (D-020 reversal); 5 V pin is a pass-through peripheral rail, never populated |
| 1   | ≥ 100 µF cap near the 3 V3 pin      | ride-through for charge-pump refresh transients (Train B discipline 2, power-budget.md) |
| 3   | ~~6 mm tactile switches~~           | superseded 2026-11-03: PIM774 carries 4 onboard buttons (SWA–SWD, press→GND, physical header pins 29/31/22/18 (BCM 5/6/25/24), MT1-4 test pts) — prev/next/menu map to SWA/SWB/SWC; enclosure provides finger access (M6). Kept as spare option. |
| 1   | ~~Button carrier~~                  | superseded — internal pull-ups on XIAO GPIOs suffice (buttons are GND-switched) |
| 1   | Master disconnect (switch + fuse)   | battery maintenance path                           |
| n   | JST-PH 2.0 (cells)                 | carrier offers **dual battery-out**: JST-PH 2P (pouch) + 2×1 2.54 mm header (18650-holder wire), same BAT+/GND nets, both connector-side of the polarity guard. XT30 rejected 2026-11-03 — oversize for ~1 A |
| 1   | 12 × 16" portrait frame + panel-cut mat | dims per upstream `docs/hardware.md`         |

## Station (outdoor, mains) — Pi 4B + component

The detection station is the **BirdNET-Go component** (D-021), installed per
its own docs on the existing Pi — light footprint (binary + mic + SD card):

| Qty | Part                          | Notes                                        |
| --- | ----------------------------- | -------------------------------------------- |
| 1   | Pi 4B (existing)              | hosts BirdNET-Go + owned controller          |
| 1   | USB mic (~$17)                | any decent USB mic; ported into the weatherbox |
| 1   | Micro-SD ≥ 32 GB              | detection recordings + BirdNET-Go state      |
| 1   | Pi PSU (quality)              | unattended outdoor operation                 |
| n   | Enclosure hardware: shells, gaskets, gland, mic port | M6 OpenSCAD; mic mount & backing seeded from AV `frame/hardware` (STEP/3MF, D-017) |

## Bench (consumable/tooling)

| Item                          | Purpose                    |
| ----------------------------- | -------------------------- |
| Current logger / shunt + DAQ | M1 refresh curve, M2 sleep |
| Multimeter, DSO (nice-to-have)|                            |

## Explicitly deferred (revisit post-M5)
Battery charging circuit (top-up USB-C port), PCF85063 RTC backup,
solar trickle, 16 MB-flash XIAO or SD expansion for a deeper image ring,
speaker/playback of detection clips (component can do it; weatherbox keeps
it silent in v1).

- **SD expansion**: now tracked as the ring-depth lever (2026-11-03) —
  SPI-mode SD on spare SuperMini pins is the no-PCB path; SDIO slot is
  the carrier-PCB path (bundles board-mount + future board generation).
  Card: SDHC ≤ 32 GB, small/class-10 preferred (3.3 V, no translation).
