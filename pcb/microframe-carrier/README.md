# microframe-carrier — carrier PCB for the PIM774 (Inky Impression 13.3")

> **DO NOT ORDER OR PLUG IN SPIN-1 (2026-12-23, D-029).** J1 is wired by BCM
> number instead of physical pin number, and series diode D1 blocks either
> charging or discharging, and D2 appears reversed. ERC/DRC cannot see these faults. The "PASS" gate
> below predates this finding.

Spin-1 carrier: **ESP32-S3-MINI-1-N8** + 1S Li-ion charge (TP4056) + USB-C +
microSD + dual battery-out (JST-PH 2P **and** 2×1 2.54 mm header) + 2×20 header
plugging the PIM774's 40-pin socket. The panel's 5 V header pin is
**never connected** (PIM774 is 3 V3-primary, D-020).

Authoritative references: [`docs/DECISIONS.md`](../../docs/DECISIONS.md) § D-023
(spec + receipts) and [`BOM.md`](../../BOM.md) (sourcing + supersessions).
The FINAL carrier pin map lives in THIS file (frozen 2026-11-05 from the
routed board); the XIAO bring-up map is [`fw/README.md`](../../fw/README.md),
electrical contract receipts in
[`docs/hardware/el133-concordance.md`](../../docs/hardware/el133-concordance.md).

## Inventory
| Path | What |
|---|---|
| `microframe-carrier.kicad_sch` | The schematic — 30 components, A2; hand-drawn (wire-first, no-connect markers on all unused pins) 2026-11-04, TPs swept 2026-11-05 |
| `microframe-carrier.kicad_pcb` | The routed board — 2-layer, JLC-standard process, routed + gate-passed 2026-11-05 |
| `symbols/local.kicad_sym` | Project symbol lib `Local`: official Espressif `ESP32-S3-MINI-1` (vendored from espressif/kicad-libraries) + `JST_PH_B2B-PH-K_1x02`, `HDR_2x20_P2.54`, `MICRO_SD_8P` |
| `footprints/Espressif.pretty/ESP32-S3-MINI-1.kicad_mod` | Official 73-pad footprint (1–45 functional, 46–60 GND, 61 = EPAD×9, 62–65 corners) |
| `EasyEDA_Lib/` + `fp-lib-table` | JLCPCB (CDFER) footprint pack index, project-pinned; loader config in `jlc-kicad-lib-loader.ini`; STEP samples in `EASYEDA_MODELS/` |
| `bom.csv`, `netlist.json`, `microframe-carrier-erc.json`, `microframe-carrier-drc.rpt` | Exports of record (`kicad-cli sch/pcb export`) |
| `microframe-carrier.kicad_pro` | Project file; pins `Local` (symbol) + Espressif/PCM_JLCPCB/EasyEDA_Lib fp libs; holds the 4 DRC exclusions (KiCad 10 stores them here, not in the board) |

## Frozen pin map (carrier ↔ PIM774 header pin) — FINAL 2026-11-05
Extracted pad-by-pad from the routed PCB (source of truth), then
cross-checked against the gated sheet. Supersedes the 2026-11-03
provisional map (D-023 keeps the history).

| Net | U1 GPIO (module pin) | J1/J5/J4 pin | PIM774 function |
|---|---|---|---|
| 3V3 | 3V3 (3) | 1 | panel power (3V3-primary) |
| GND | GND ×24 | 38 | |
| DISP_CS0 / RST / DC / CS1 / BUSY / MOSI / SCLK | 1/2/4/5/6/7/8 (5,6,8,9,10,11,12) | 26/27/22/16/17/10/11 | panel SPI (dual-CS, busy polled) |
| BTN_BACK / PREV / NEXT / MENU | 9/10/12/13 (13,14,16,17) | 25/24/5/6 | **panel-integrated** buttons (SWC/SWD/SWA/SWB, press→GND, internal pull-ups; MT1–4 on panel) — carrier forwards only |
| PANEL_LED | 11 (15) | 13 | **panel-integrated** status LED, push-pull OUT HIGH = on (inky `examples/spectra6/led.py`); panel carries 1.5 kΩ series R (sheet-confirmed) — no carrier R needed (~2 mA) |
| I2C_SDA / I2C_SCL | 17/14 (21/18) | 2 / 3 (+ Qwiic ×2, JP2) | panel I²C bus; terminates at panel EEPROM24 (0x50 factory ID) |
| BCM4 / GP18 | 18/38 (22/34) | 4 / 18 | panel expansion GPIOs (sheet-confirmed pin 18 for GP18, 2026-11-05) |
| EEPROM_WP | 3V3 constant | 12 | factory-ID EEPROM write-protect (read-only in service) |
| U0TXD / U0RXD (console) | 43/44 (39/40) | 15 / 14 | console nets doubled onto the panel's UART_TX/RX — panel boot chatter on the debug console |
| XTAL_P / XTAL_N | 15/16 (19/20) | — | 32.768 kHz RTC crystal X1 (C32346) + CXT1/2 12 pF |
| SD_CS / CMD / CLK / D0 | 47/48/26/21 (27,30,26,25) | J5 2/3/5/7 | SPI-SD now; DAT1/DAT2 NC (1-bit SDMMC later, would need D1/D2/D3) |
| **CHRG** (TP4056 CHRG#) | 45 (41) | U3:7 | charge-status input — G45 strap pin, internal weak pull-down idles LOW = "charging/indeterminate", correct for active-low open-drain; firmware mirrors to PANEL_LED |
| USB_DP / DM | 19/20 (23/24) | J4 A6/B6, A7/B7 | R8 1.5 kΩ DP pull-up, D3/D4 SMBJ3.3CA clamps, R1/R2 5.1 k CC |
| EN / GPIO0_BOOT / GPIO3_STRAP | EN(45) / 0(4) / 3(7) | — | SW_EN, SW_BOOT, R3/R4/R5 10 kΩ pull-ups, C1 1 µF EN RC |

Spares: **G39, G40, G41, G42, G46** (39-42 JTAG cluster, 46 strap-adjacent).
Retired vs provisional map: G4 (→ DC), G11 (was NEXT, → LED), G14 (was
PREV, → SCL), G17 (was SD_CLK, → SDA), G18 (was D0, → BCM4), G21
(stays D0), G26 (was CMD, → CLK), G33/G34 (were CMD/GP18 — **N8
flash-bonded, illegal**, re-homed), G47/G48 (were spares, → CS/CMD).

Power tree: `J4 VBUS ─┬─ U2 AMS1117 (C6186) → 3V3` (USB-paid Iq; ~300 mA refresh
headroom) `├─ U3 TP4056 VCC` and `BATT (cell) ─ D1 SS14 guard → U3.BAT → D2 SS14
OR → 3V3`. RPROG = 3.6 kΩ ≈ 306 mA (R = 1100/IBAT, verified vs LCSC C16581).
TEMP→GND (NTC disabled), CE floating = enabled, U3 EP→GND. U3 CHRG# → G45
(charge-status input, see pin map). Dual battery-out:
J2 (JST-PH, pouch) and J3 (1×2 header, 18650), both connector-side of the
polarity guard.
Gate-caught defect (2026-11-05, netlist audit): the VBUS → U2.VIN junction
had dropped during the layout edits (ERC stayed green — a source-less power
net is not an ERC class); board would not have enumerated from USB. Restored;
now VBUS = {J4 A9/B9, C2, C3, U2:3, U3:4}. Lesson kept in the commit log.

## Gate (kicad-cli 10.0.5, 2026-11-05, final routed state)
**Verdict: PASS for spin-1.**

*Sheet — `sch erc`: 0 errors, 47 benign findings:*

| Class | Count | Detail |
|---|---|---|
| pin_to_pin (warning) | 44 | 4-leg SW_EN/SW_BOOT pole pairs + AMS1117 VOUT/tab + U3 GND/EP — informational, not faults |
| lib_symbol (warning) | 3 | kicad-cli sandbox library table only (CLI doesn't read project/global tables); the sheet embeds `lib_symbols` and the GUI tables resolve everything |

Netlist diff against D-023: 30/30 components, every net terminalized,
sheet↔board pad-level parity **0 conflicts** (also asserted by
`pcb drc --schematic-parity`). No-connect markers on all unused pins
(J1 ×23 incl. 5 V pin 2, U1 flash/JTAG/strap-adjacent spares, J5 ×3
DAT1/DAT2/DET, J4 ×2 SBU, U3 ×2 STDBY#/CE) — PNC class zero by design.
Test points: owner removed from board and swept from sheet 2026-11-05
(probe-on-headers policy; CHRG# now has a GPIO anyway).

*Board — `pcb drc --severity-all` (final 2026-11-05): **0 violations.***
Four exclusions live in `.kicad_pro` (`board.design_settings.
drc_exclusions`, UUID-keyed — KiCad 10 keeps them in the PROJECT file,
not the board): 2× hole_clearance on the genuine JLC
`TYPE-C-SMD_HX-TYPE-C-16PIN` footprint (shield-tab GND pad vs NPTH
positioning hole, 0.20 mm < 0.25 mm — vendor geometry) and 2×
silk_edge (U1 fab-outline edge clips). Every other finding from the
routing pass was genuinely fixed (CC-pad clearances, Edge.Cuts
dimensions, thermal spokes, duplicate vias, dangling stubs, silk).

## How it was built (repeatable)
First pass built through **kicad-mcp-pro** (expert profile)
`sch_build_circuit` (auto-layout, A2) from the net spec above — a
label-based netlist that passed ERC but read poorly. **Hand-redrawn in the
GUI 2026-11-04**: wire-first connectivity, power symbols, no-connect markers
on every unused pin, D5/R6 retired (the panel LED supersedes the carrier
LED). **Laid out and routed in the GUI 2026-11-05** — the layout exercised
the fully-matrixed S3 SPI/UART/I²C, so the final GPIO map moved well past
the provisional one (retirement log under the pin map); test points
dropped (owner, probe-on-headers). Validation throughout was twofold
because a redraw can drift from the net spec: `kicad-cli sch erc
--format json` **and a netlist diff against the D-023 spec** — that gate
caught the redraw's VDD/VSS swap, the split EN node, a J1 GND off-by-one,
**and (2026-11-05) the severed VBUS → LDO-VIN junction, which ERC cannot
see**; conversely the first pass's own microSD mis-mapping (CMD on the
DAT0 pad) is what the redraw fixed.

**MCP server operational note (non-obvious, cost us a session):**
the server's symbol catalog resolves from a single directory, configured by
`symbol_library_dir` in `~/.config/kicad-mcp-pro/config.toml`
(env `KICAD_MCP_SYMBOL_LIBRARY_DIR`), *not* documented in the project's docs.
Default discovery = `/usr/share/kicad/symbols` (system libs only — it never
sees the global `sym-lib-table`, the 3rdparty dir, or project tables).
This project uses a curated index: `~/.local/share/kicad-mcp-pro/symbols/`
holding symlinks named exactly as the sheet's lib_ids demand
(`Device`, `power`, `Connector_Generic`, `PCM_JLCPCB-*`, `Local`
→ this repo's `symbols/local.kicad_sym`, live). The catalog keys libraries by
**file stem** and the configured dir **replaces** (not augments) the default.

## Known spin-1 gaps (deliberate)
- SBU1/SBU2 and microSD DAT1/DAT2/DET no-connect (1-bit SDMMC headroom kept)
- USBLC6-2SC6 absent from the JLC lib → SMBJ3.3CA substitute (note for later spins)
- No NTC (TEMP→GND); charger temp protection disabled — charge state observable on G45 (CHRG) for firmware/logging
- No test points (owner removed 2026-11-05): everything probeable on headers/pads
- No reset-watchdog hardware beyond the EN RC + SW_EN

## Next
Gate-passed for ordering: BOM.csv + netlist.json are the exports of
record; JLCPCB order prep = gerber zip (F/B cu+mask+silk, drill, edge cuts)
+ BOM/CPL against the LCSC codes in `BOM.md`. Post-order bring-up is M2
(deep-sleep measurement, station RSSI — kill-point per D-023).
