# Bill of Materials (skeleton — M0)

Prices/availability unchecked. **⚠ verify** items block M1.

## Frame (indoor, battery)

| Qty | Part                                | Notes                                              |
| --- | ----------------------------------- | -------------------------------------------------- |
| 1   | Pimoroni Inky Impression 13.3" PIM774 | the panel board (EL133UF1, Spectra 6)            |
| 1   | Seeed XIAO ESP32-S3 (8 MB OPI PSRAM) | any PSRAM variant works; 8 MB preferred          |
| 3–4 | 18650/26650 protected, 2500 mAh+    | bank size frozen at M5; 4×2500 working assumption |
| 1   | 5 V ≥ 3 A boost converter (sync)    | LiPo → 5 V rail: PIM774 5 V pin + XIAO 5 VIN (D-020) |
| 1   | 1 A 3 V3 LDO + Schottky + jumper    | populates the 3 V3 pin **only if** M1 bench says the board wants it |
| 1   | Bulk cap on 5 V rail                | ride-through for refresh peaks                     |
| 3   | 6 mm tactile switches               | prev / next / menu (bottom edge)                  |
| 1   | Button carrier: perfboard or small PCB | with 10 kΩ pulldowns (or internal pulldowns)   |
| 1   | Master disconnect (switch + fuse)   | battery maintenance path                           |
| n   | JST-PH (cells) / XT30 (bank out)    |                                                    |
| 1   | 12 × 16" portrait frame + panel-cut mat | dims per upstream `docs/hardware.md`         |

## Station (outdoor, mains) — Pi 4B + component

The detection station is the **AvianVisitors component** installed per its own
README; its BOM (from `reference/avianvisitors/README.md`) applies there:
Pi (existing), **USB lavalier microphone (~$17)**, micro-SD ≥ 32 GB, Pi PSU.

| Qty | Part                          | Notes                                        |
| --- | ----------------------------- | -------------------------------------------- |
| 1   | Pi 4B (existing)              | hosts the component + owned controller/bridge|
| 1   | USB lavalier mic (AV BOM part)| component's recommended mic; ported into weatherbox |
| 1   | Micro-SD ≥ 32 GB              | BirdNET-Pi + detection recordings            |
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
