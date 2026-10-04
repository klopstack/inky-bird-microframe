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

Back-solving their endurance claim — and now corroborated by a
manufacturer-class spec: **a full 13.3" Spectra-6 refresh costs
≈ 8–10 mWh**. Waveshare's sibling 13.3" Spectra 6 HAT+ (same panel, same
HAT+ header class) lists **total refresh power < 0.5 W** over a 19 s full
refresh (≈ 9.5 mWh ✓) and raw-panel standby current < 0.01 µA (the panel
itself holds at effectively zero; any idle draw is the carrier board's
electronics). Rail current depends on which header rail is fed: ~100 mA
average from 5 V, ~150 mA average from 3.3 V, with charge-pump transients
on top (hence the bulk cap). The WiFi leg is ≈ 1.6 mWh; deep sleep
≈ 0.2 mWh per hour.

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

## Power trains (resolve from the D-020 bench result)

- **Train A** (board's true input = 5 V): LiPo → 5 V sync boost (3 A) →
  5 V pin + XIAO 5 VIN; 3 V3 pin unconnected.
- **Train B** (3 V3-alone — presumed, owner steer 2026-10-04): LiPo →
  **XIAO BAT pin** (onboard charger + power path); **XIAO 3V3 → display
  3 V3 pin**. **Zero discrete regulators** — the XIAO carries all
  regulation and battery circuitry. This is valid because the display
  takes its feed from the XIAO's *regulated* 3.3 V output (not the raw
  cell). Three disciplines make it safe:
  1. **Firmware sequencing rule**: the radio sleeps *before* DTM/refresh
     begins — WiFi and panel refresh never overlap on the shared LDO
     (droop mid-refresh is the classic panel-fault setup).
  2. **Bulk cap near the display's 3 V3 pin** (≥ 100 µF) to ride the
     charge-pump transients the LDO can't.
  3. **Protected cells** (built-in over-discharge cut-off — a 1A charger
     does not protect a dead-leave) + polarity discipline on the battery
     connector. M1's refresh current log verifies residual droop margin;
     the documented contingency if margin is thin is a dedicated 1 A LDO
     on the display feed (kept on the BOM, not populated by default).

  Side effects: USB-C top-up charging is nearly free (XIAO's ~1 A
  charger ⇒ top-up time ∝ bank size — feeds the M5 sizing); master
  disconnect + fuse still protect the service path.

## Electrical notes (bench-verify at M1/M2)

1. **PIM774 power input — 5 V-primary design, M1 bench adjudicates (D-020)**.
   The 40-pin header carries both 5 V and 3 V3, and no public Pimoroni
   schematic confirms which the 13.3" board consumes. Family evidence:
   Impression 4" runs on 3 V3 alone (Pimoroni support, forum thread 20768);
   the 5.7" schematic taps the 5 V pin; Waveshare's sibling 13.3" Spectra
   6 HAT+ lists operating voltage **3.3 V/5 V** with onboard translators.
   Design: the battery boost feeds the **5 V pin** (and the XIAO rides the
   same 5 V rail); the **3 V3 pin is left unpopulated by default** behind an
   optional Schottky-diode + jumper, wired in only if the bench shows the
   board needs it (the diode guards against fighting a 3 V3 that the board
   derives from 5 V itself). Neither polarity mistakes is destructive —
   worst case an unfed rail idles.
   Bench procedure (M1, before the full chain is trusted):
   (a) continuity-map the PIM774's 40-pin;
   (b) 5 V only, current-limited 2 A: log idle current, run one full
       refresh, log the peak/average (expect ≤ ~100 mA avg, < 0.5 W);
   (c) 3 V3 only, limited 1.5 A: does it function at all?
   (d) record the board's true input rail → wire the chain to match;
       log everything here.
2. **Rails and headroom**: refresh (< 0.5 W total ⇒ ≤ ~150 mA average
   at 3.3 V) plus charge-pump transients. Train A: 2–3 A boost, headroom
   trivial. Train B: everything rides the XIAO's onboard 3.3 V
   regulator — governed by the three disciplines in § Power trains
   (sequencing, bulk cap, protected cells); M1's current log verifies
   residual droop margin, and the contingency is the dedicated 1 A LDO
   (BOM, not populated by default).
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
