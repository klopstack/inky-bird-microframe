# microframe-carrier — carrier PCB for the PIM774 (Inky Impression 13.3")

Spin-1 carrier: **ESP32-S3-MINI-1-N8** + 1S Li-ion charge (TP4056) + USB-C +
microSD + dual battery-out (JST-PH 2P **and** 2×1 2.54 mm header) + 2×20 header
plugging the PIM774's 40-pin socket. The panel's 5 V header pin is
**never connected** (PIM774 is 3 V3-primary, D-020).

Authoritative references: [`docs/DECISIONS.md`](../../docs/DECISIONS.md) § D-023
(spec + receipts) and [`BOM.md`](../../BOM.md) (sourcing + supersessions).
Frozen firmware-facing pin map: [`fw/README.md`](../../fw/README.md),
[`docs/hardware/el133-concordance.md`](../../docs/hardware/el133-concordance.md).

## Inventory
| Path | What |
|---|---|
| `microframe-carrier.kicad_sch` | The schematic — 43 components, 36 signals, A2; hand-drawn (wire-first, no-connect markers on all unused pins), 2026-11-04 |
| `symbols/local.kicad_sym` | Project symbol lib `Local`: official Espressif `ESP32-S3-MINI-1` (vendored from espressif/kicad-libraries) + `Test_Point`, `JST_PH_B2B-PH-K_1x02`, `HDR_2x20_P2.54`, `MICRO_SD_8P` |
| `footprints/Espressif.pretty/ESP32-S3-MINI-1.kicad_mod` | Official 73-pad footprint (1–45 functional, 46–60 GND, 61 = EPAD×9, 62–65 corners) |
| `bom.csv`, `netlist.json` | Exports of record (`kicad-cli sch export`) |
| `microframe-carrier.kicad_pro` | Project file; pins `Local` (symbol) + Espressif/PCM_JLCPCB/system fp libs |

## Frozen pin map (carrier ↔ PIM774 header pin)
| Net | U1 GPIO (module pin) | J1 header pin | PIM774 function |
|---|---|---|---|
| 3V3 | 3V3 (3) | 1 | panel power (3V3-primary) |
| GND | GND ×24 | 38 | |
| DISP_MOSI / CS0 / SCLK / CS1 / DC / RST / BUSY | 1/2/5/6/7/8/9 (5,6,9,10,11,12,13) | 10/26/11/16/22/27/17 | panel SPI (dual-CS, busy polled) |
| BTN_NEXT / MENU / BACK / PREV | 11/12/13/14 (15,16,17,18) | 5/6/25/24 | **panel-integrated** buttons (SWA–SWD, press→GND, internal pull-ups; MT1–4 on panel) — carrier forwards only |
| PANEL_LED | 48 (30) | 13 | **panel-integrated** status LED, push-pull OUT HIGH = on (inky `examples/spectra6/led.py`); ex-carrier LED GPIO (D5/R6 retired 2026-11-04); panel carries 1.5 kΩ series R (sheet-confirmed) — no carrier R needed (~2 mA) |
| XTAL_P / XTAL_N | 15/16 (19/20) | — | 32.768 kHz RTC crystal X1 (C32346) + CXT1/2 12 pF |
| SD_CS / CMD / CLK / D0 / D3 | 10/26/17/18/21 (14,26,21,22,25) | — | SPI-SD now, 1-bit SDMMC later (J5, DAT1/DAT2 unpopulated spin-1) |
| USB_DP / DM | 19/20 (23/24) | — | J4, R8 1.5 kΩ DP pull-up, D3/D4 SMBJ3.3CA clamps |
| U0TXD / U0RXD | 43/44 (39/40) | — | TP8/TP9 debug pads |
| EN / GPIO0_BOOT / GPIO3_STRAP | EN(45) / 0(4) / 3(7) | — | SW_EN, SW_BOOT (carrier buttons), R3/R4/R5 10 kΩ pull-ups, C1 1 µF EN RC (10 kΩ/1 µF per module spec) |

Power tree: `J4 VBUS ─┬─ U2 AMS1117 (C6186) → 3V3` (USB-paid Iq; ~300 mA refresh
headroom) `├─ U3 TP4056 VCC` and `BATT (cell) ─ D1 SS14 guard → U3.BAT → D2 SS14
OR → 3V3`. RPROG = 3.6 kΩ ≈ 306 mA (R = 1100/IBAT, verified vs LCSC C16581).
TEMP→GND (NTC disabled), CE floating = enabled, U3 EP→GND. Dual battery-out:
J2 (JST-PH, pouch) and J3 (1×2 header, 18650), both connector-side of the
polarity guard.

## ERC gate (kicad-cli 10.0.5 `sch erc`, 2026-11-04, on the hand redraw)
**Verdict: PASS for spin-1** — zero errors: no shorts, no dangling wires,
no unconnected pins, no undriven power. All 36 signals verified by netlist
diff against the D-023 spec (wire-based sheet, so nets carry KiCad's
auto-names — `Net-(...)` — plus `unconnected-(...)` no-connect marker nets).
Unused pins carry explicit no-connect markers (J1 ×26 incl. 5 V pin 2,
U1 ×14 spares, J5 ×3 DAT1/DAT2/DET, J4 ×2 SBU, U3 ×1 CE floating = enabled),
which is why PNC stays at zero by design. Residuals, all expected:

| Class | Count | Detail |
|---|---|---|
| pin_to_pin (warning) | 44 | 4-leg SW_EN/SW_BOOT pole pairs + AMS1117 VOUT/tab + U3 GND/EP — informational, not faults |
| lib_symbol / footprint_link (warning) | 22 | kicad-cli sandbox library table only (CLI doesn't read project/global tables); the sheet embeds `lib_symbols` and the GUI tables (global `sym-lib-table` + project pins) resolve everything |
| isolated_pin_label (warning) | 1 | SD_CS — single-pin net; label documents the name |

## How it was built (repeatable)
First pass built through **kicad-mcp-pro** (expert profile)
`sch_build_circuit` (auto-layout, A2) from the net spec above — a
label-based netlist that passed ERC but read poorly. **Hand-redrawn in the
GUI 2026-11-04**: wire-first connectivity, power symbols, no-connect markers
on every unused pin, D5/R6 retired (the panel LED on G48 supersedes the
carrier LED). Validation is twofold because a redraw can drift from the
net spec: `kicad-cli sch erc --format json` **and a netlist diff against the
D-023 spec** — that gate caught the redraw's VDD/VSS swap, the split EN
node, and a J1 GND off-by-one; and conversely the first pass's own
microSD mis-mapping (CMD on the DAT0 pad) is what the redraw fixed.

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
- No NTC (TEMP→GND); charger temp protection disabled — monitored via TP1/TP2
- No reset-watchdog hardware beyond the EN RC + SW_EN

## Next
Layout phase: footprint sync from this sheet (`pcm_jlcpcb` fp table for
assembly, Espressif pretty for U1), board outline + battery bay + PIM774
mounting, DRC/DFM gate, then JLCPCB order prep (BOM.csv + CPL export).
