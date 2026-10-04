# Power Budget

Target: **multi-month** on a small LiPo bank, with ~hourly wake-ups.

## Measured/authoritative anchors

Soldered Electronics' **Inkplate 13SPECTRA** (identical Spectra-6 13.3" panel
class, ESP32-S3, all-in-one, $329; specs publicly disclosed) is the closest
commercial analog and publishes its budget:

| Item                        | Value                                  |
| --------------------------- | -------------------------------------- |
| Deep sleep (whole board)    | **14 µA**                              |
| WiFi wake + fetch           | ~8 s at ~200 mA                        |
| Full refresh                | ~19–20 s                               |
| Claimed endurance           | 3000 mAh → **40–50 days at 24 full updates/day** |
| Refresh time (cross-vendor) | 19 s for Inky Impression 13.3 / Inkplate 13 / Waveshare HAT+E |

Back-solving their endurance claim: **a full 13.3" Spectra-6 refresh costs
≈ 8–10 mWh** (roughly 0.15–0.45 A average from the 5 V rail over ~20 s — the
panel's internal charge pumps do the heavy lifting). The WiFi leg is ≈ 1.6 mWh;
deep sleep ≈ 0.2 mWh per hour.

> ⚠️ Estimates until M2/M5 bench data replaces them. Our board (XIAO + PIM774
> + 5 V boost + button bar) will leak more than Soldered's integrated board;
> budget **25–40 µA** board-level deep sleep until measured.

## Per-cycle cost (strict hourly, every cycle repaints)

| Leg            | Energy    |
| -------------- | --------- |
| deep sleep 59 min | ~0.2 mWh |
| WiFi 8–10 s @ ~200 mA | ~1.6–2.0 mWh |
| transfer 960 KB   | < 0.1 mWh |
| full refresh ~20 s| **~8–10 mWh** |
| **total**    | **~10–12 mWh** |

Daily (24 cycles): **~0.25–0.29 Wh/day**.

## Bank sizing (no gating — worst case)

| Bank            | Energy (≈3.7 V) | Endurance |
| --------------- | --------------- | --------- |
| 3 × 2000 mAh    | ~22 Wh          | ~45 days  |
| 3 × 2500 mAh    | ~28 Wh          | ~55–60 days |
| 4 × 2500 mAh (working assumption, ~7.5 Ah) | ~37 Wh | **~3.5–4 months** ✓ |
| 4 × 2500 + refresh gating (below) | | **~5–8 months** |

With **D-007 refresh gating** — hourly *checks* but repaint only when the
selected plate's SHA changes (realistic backyard rate: 2–4 new selections/day
plus event-priority detection bumps) — daily draw falls to ~0.03–0.06 Wh:
the same 7.5 Ah bank runs **5–8+ months**. This is the headline lever.

## Weight / packaging

Cylindrical cells beat pouches by mass here: ~45–50 g per 2500 mAh 18650
(≈45 mAh/g... i.e. 4×2500 mAh ≈ 200 g) vs ~90 g/Ah for a comparable pouch.
26650 (longer; check frame-back depth at M6) is the alternative.

## Electrical notes (bench-verify at M1/M2)

1. **Peak currents**: refresh draws from the **5 V rail** (panel charge
   pumps). Size the LiPo→5 V boost for ≥2–3 A sustained with adequate input
   capacitance; Soldered-class boards run ~14 µA sleep off the same panel.
2. **PIM774 power input unconfirmed**: normally fed 5 V (and 3 V3) from the
   Pi 40-pin header. Must verify pin assignments with Pimoroni's schematic/
   support before ordering the boost chain (action in M0/M1).
3. **Deep-sleep leaks**: XIAO USB-C ESD/USB PHY, boost quiescent, unregulated
   LDO on the 5 V rail — prefer switching rails; measure with DMM at battery
   terminals with panel disconnected from 5 V? (panel holds image unpowered;
   confirm panel VCC pin behaviour at deep sleep — the board may idle-draw
   through its level shifters; a MOSFET gate under MCU control can cut the
   PIM774 fully if measured needed.)
4. **Cell management**: parallel cells ⇒ matched capacity/SOC, protected
   cells or an external PCM strip, fuse + manual master disconnect, no
   charging in v1 (top-up port = later revision).
5. **Schedule robustness**: no coin-cell RTC on XIAO S3 ⇒ ULP timer + NTP
   re-anchor each wake; ±minutes of drift tolerated (hour-granularity
   product). Optional PCF85063 if soak tests show drift pain.

## Measurement plan

- M1: bench shunt meter: log full-cycle current curve (expect refresh plateau
  ~0.3–1 A on 5 V); fill in the table above with real numbers.
- M2: deep-sleep current with panel attached, buttons idle; identify top 3
  contributors if >40 µA.
- M5: 72 h soak of the assembled frame: predicted vs actual discharge,
  per-event breakdown via the frame's own counters (cycles, refreshes, polls).
