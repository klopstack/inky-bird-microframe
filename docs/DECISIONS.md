# Decision Log

Decisions are append-most; superseded decisions stay, marked ~~struck~~ + pointer.

## 2026-10-04 — Project kickoff

### D-001 · Port, don't invent
The ESP32-S3 firmware is a **faithful line-for-line translation** of Pimoroni's
canonical Spectra 6 driver `reference/inky/inky/inky_el133uf1.py` (MIT,
`pimoroni/inky`). We do not redesign the init sequence, timing, busy-handling or
pixel packing. Each firmware function carries a source-reference comment
(`# inky_el133uf1.py:Lxxx`) so drift is visible in review. Community ports
(`el133-pico-driver`, `esp32-el133`) are consulted only as corroboration of
behaviour, never as the authority.
Reason: zero tolerance for home-grown panel logic — a mis-stepped EL133UF1
sequence can fault the panel (see D-005).

### D-002 · Adopt inky-bird-frame (MIT) as the station controller
We fork/vendor [veteranbv/inky-bird-frame](https://github.com/veteranbv/inky-bird-frame)
rather than rewriting its controller. Its responsibilities — discovery sources,
plate generation, independent review, catalog state, checksums, rotation
selection (shuffle bag), display-telemetry intake — are adopted unchanged where
practical.
Reason: battle-tested, private-by-design (no coordinates/machine paths leave
the host), and it already speaks the BirdNET ecosystem.

### D-003 · Swappable AI backend
Upstream drives generation/research/review by exec'ing the Codex CLI
(subscription) via `codex_runner.py` with fixed prompts (`prompts.py`) and JSON
schemas (`models.py`). We introduce a **backend seam**: config selects
`codex` (default, untouched path), `claude` (Anthropic — Claude Code CLI
subprocess mirroring the codex-runner shape, or Messages API with structured
output; chosen at implementation time), and later `local` (deferred).
Prompts, schemas, review loops and all post-LLM validation stay shared.
Reason: user requirement — Anthropic today, local model eventually.

### D-004 · Rotation stays upstream; only the last metre changes
The upstream display node owns rotation selection (`selection.py`,
`DisplayState`, shuffle bag) and POSTs health telemetry to the controller.
Our Pi 4B runs **that same code**; the ESP's microframe bridge replaces only
the final act: instead of blitting pixels over SPI to a local Inky, the bridge
packs the selected *display image* into the 960,000-byte panel buffer (using
the exact `inky` quantisation/packing algorithm) and serves it to the ESP.
Reason: maximum reuse, zero reimplementation of rotation/trust logic.

### D-005 · Driver quirks to reproduce verbatim
From `inky_el133uf1.py` (authoritative):
- `_send_command` asserts DC low and sleeps **0.3 s** before shifting the
  command byte (`L417-419`). This pacing is mandatory on Spectra 6; ~25 init
  commands ⇒ ~7.5 s of it alone. Measured refresh times vary (19 s Pimoroni
  vs 35 s community) largely on whether ports kept this.
- During refresh the BUSY line is **active-low**: `_refresh_wait()` (L280-304)
  waits for the line to drop then rise. The docstring warns: sending `POF`
  mid-refresh latches the panel into a fault state only cleared by full power
  removal. Our port replicates both phases and the 65 s timeout.
- Pixel path (`show()`, L332-354): optional flips → `rot90(-1)` → split the
  1600-column image at column 600 into `buf_a`/`buf_b` → 4-bit pack, high
  nibble = even pixel.
- Colour codes: B=0, W=1, Y=2, R=3, (4 unused), blue=5, G=6; sequential
  quantisation indices remapped `[0,1,2,3,5,6]` (L398).
- SPI at 10 MHz, 4-wire (mode 0); CS0/CS1 independently addressed per half.
Reason: these are the documented failure modes of the panel family.

### D-006 · Connectivity: pull, not push
The ESP is a **client**. Scheduled wake (ULP timer, wall-clock anchored, NTP on
each wake) → small manifest GET → full 960 KB frame GET **only when the
content hash changed** → render → deep sleep. Buttons can force an immediate
cycle from the locally cached ring without any network contact.
Reason: a push channel (MQTT/WebSocket) would keep the radio alive and defeat
the power budget. Poll cost (~1–2 mWh) is noise next to a refresh (~8–10 mWh).

### D-007 · Update cadence & refresh gating
"Hourly" means **hourly check**, not hourly repaint. Repaint happens only when
the selected image's SHA-256 differs from what's on the panel, plus a
configurable quiet-hours window (default: none, adjustable in menu). The
shuffle-bag rotation from upstream determines *which* plate is selected per
tick; re-selection of an already-displayed plate costs nothing.
Reason: the single biggest lever on battery life (see `power-budget.md`).

### D-008 · Image preparation is server-side; algorithm is Pimoroni's
Frames are packed on the Pi: panel-sized plate image → 6-colour quantisation
with the inky-python algorithm (**saturation-blended palette,
Floyd–Steinberg dither via Pillow**, P-mode 6-colour images skip dithering) →
remap → 4-bit pack. Golden tests compare our packer byte-for-byte against
`inky` in a venv on the same hardware-less input.
Reason: on-device, the RGB888 intermediate is 5.76 MB of PSRAM and slow to
move; server-side the algorithm is inspectable and iteratable. The ESP is a
dumb terminal: store, verify, blit, sleep.

### D-009 · Buttons
Three tactile switches, bottom edge: **LEFT = previous**, **RIGHT = next**
(walk the flash image ring; no network needed), **CENTRE held = menu**
(update interval in minutes, quiet hours, debug test pattern, factory reset).
Menu state and all settings persist in NVS. Button pins are configured as
deep-sleep GPIO wake sources.
(The PIM774 board's own 4 buttons are ignored; they're inaccessible in the
final enclosure.)

### D-010 · Power system
- Battery: parallel bank of protected 18650/26650 cells (count fixed in M5;
  working assumption 3×2500 mAh ≈ 7.5 Ah, ~150 g) with a master disconnect.
  No charging circuit in v1 (USB-C top-up port on the board is a later option).
- Rail: LiPo → 5 V/≥3 A boost (refresh peaks on the 5 V rail, see
  `power-budget.md`) → PIM774 5 V input; 5 V → 3.3 V LDO/buck for the XIAO.
  **Verify PIM774's power inputs against the Pimoroni schematic before M1**
  (board is normally fed 5 V from a Pi header; no public schematic found in
  `pimoroni/inky`, which only ships pHAT hardware files).
- Multi-month target: strict-hourly repaint ≈ 4 months at 7.5 Ah per Soldered's
  disclosed budget for the identical panel; refresh gating pushes it farther.
- The Pi 4B station is mains-powered, always on.

### D-011 · Station hardware — ~~superseded by D-014/D-015~~
_(Originally: assemble BirdNET-Go + USB mic feeding the upstream
BirdNET-Go provider. Replaced once the detection station was recognised as
something that already exists upstream as a complete appliance — we consume
it as a component instead of assembling parts of it.) Retained from D-011:
the Pi 4B, outdoor, mains-powered, USB microphone._

### D-012 · Enclosures
Two parametric (OpenSCAD) parts:
1. **Frame back**: retains PIM774 against the 12×16 portrait frame backing,
   LiPo bay + disconnect, XIAO + button-bar carrier, cable channels, service
   hatch for battery swap.
2. **Pi weatherbox**: sealed box with mic port/grille, venting strategy
   (silicone gasket + desiccant or membrane vent — decided against rain
   exposure during M6), antenna clearance, mounting (pole/eave).
Reason: user requirement; design inputs come from measured panel/board
dimensions captured at M1 (mat opening follows upstream `docs/hardware.md`).

### D-013 · Repo & tooling
Repository: `~/projects/inky-bird-microframe` (dedicated, standalone — the
calculation-adjacent calcuLinux Yocto tree is not touched). Firmware:
PlatformIO + Arduino core (ESP-IDF APIs for deep sleep/ULP/LittleFS); station:
Python 3.12 + `uv`, vendored upstream copy with pinned provenance. Reference
clones live in untracked `reference/`, refreshed via
`scripts/update-reference.sh` (pins recorded in `reference/SNAPSHOT.md`
when present).

### D-014 · Detection station = AvianVisitors, consumed as an unowned component
The station node is an **AvianVisitors install** (BirdNET-Pi + Ted Warner's
overlay: detection, retention, live collage, regional illustration bundles,
admin UI), installed per **its own README**. This repository does not vendor,
fork, or patch it. Licence note: BirdNET-Pi/AvianVisitors material is
CC BY-NC-SA 4.0 ⇒ personal, non-commercial use; everything this repo owns
lives one boundary away (D-015) under its own licence.
Reason: "treat these as components; the repo owns the controller necessary to
drive the frame, not the birdnet-pi portion."
~~Superseded by D-021 (2026-10-04)~~ — the detection base became BirdNET-Go;
the BirdNET-Pi/AvianVisitors appliance was never installed.

### D-015 · Owned controller: vendored IBF + read-only observation
Owned server-side = pinned vendored **inky-bird-frame** (MIT) + standing
patches — ① a **`birdnet-pi` provider**: *read-only* observer of the
component's local detections SQLite database (passive observation; no writes
to component state, no new protocol; mirrors the offline stance of
upstream's own `birdnet-analyzer` provider) feeding the existing
species-resolution and priority-display-turn paths; ② the **AI backend seam**
(D-003) — plus the **microframe bridge** (D-004) and packer (D-008).
Boundary rule: everything in this repo must remain meaningful with the
component entirely unmodified.
Addendum (D-021): patch ① **withdrawn** — the upstream BirdNET-Go provider
supersedes the bespoke observer. (The "microframe bridge" phrasing predates
D-018's fold-in.) The standing patch set is now **② AI seam + ③ folded
display node**.

### D-016 · Panel content: IBF plates only (resolved 2026-10-04)
The panel shows **approved inky-bird-frame field-journal plates** (plus the
firmware's built-in diagnostic test patterns). Illustration bundles
(of the kind AvianVisitors shipped) are **out of scope** for this project —
other displays/capacities later; nothing in this repository couples to them.
Consequence accepted: the AI plate pipeline (generation +
independent review, D-003) is on the critical path for new species — a
freshly detected species is not on the panel until its plate passes review;
already-approved plates turn immediately (priority display turn / shuffle
bag).

### D-017 · Enclosure seeds from AvianVisitors hardware files
AV's `frame/hardware/` ships FreeCAD + STEP (`BirdMic`, `BirdPicBacking`) and
ready prints (`birdMicPrint.3mf`, `MicMount.3mf`). Use them as geometric
starting points for the weatherbox mic port and frame-back mating faces
(adapt + credit Ted's repo in the part notes).
Reference-only since D-021: the AV software is no longer installed — its CAD
exists here purely as enclosure geometry input.

### D-018 · Display node folded into the controller; "microframe" = display side
Per upstream's own role split (controller / display node / publisher), we own
and customize the **display node by folding most of it into the controller**:
catalog parsing, selection policies, `DisplayState`, the cycle lock, and the
detection-priority logic are reused as-is; `detect_inky_display()` (EEPROM
probe for a co-located panel — the controller Pi has none) is stubbed, and the
`show_on_inky()` render step is replaced with pack (D-008) + registration
under new `/v1/micro/*` routes on the existing controller server. Display
cycles are **request-driven**: the microframe's manifest poll runs that node's
cycle, so the frame's own menu (interval, quiet hours, refresh-now) is the
sole cadence authority. Accepted deviations from upstream invariants:
selection state moves into controller state (upstream kept display
addressing out of controller state; justified by a single always-on controller
co-located with the single display client — upstream's one-controller/
one-display topology is unchanged), and `display-fetch`/`display-success`
heartbeats are recorded in-process from the cycle plus the frame's verified
`render_ok` (staleness notifications keep working). Outage behaviour is
preserved: the panel holds the last image and the frame's local ring keeps
navigation working. Terminology: **microframe** = the owned display-side
firmware in `fw/` — it drives the display and reads what the controller
provides. The standalone bridge service from earlier drafts is dissolved.

### D-019 · Port base: dmellok/el133-pico-driver (audited 2026-10-04)
The firmware port is based on **dmellok's Pico C driver**
(`reference/el133-pico-driver`) instead of an independent Python→C
translation: it is a proven C encoding of the same Pimoroni sequence,
exercised through the *identical* PIM774 header (its pin map equals
inky-python's BCM numbering via a 1:1 Pi-hat passthrough, so the XIAO S3
adaptation is purely ESP-GPIO reassignment + a transport-layer swap).

Audit against `inky_el133uf1.py` (full table in
`docs/hardware/el133-concordance.md`, M1):
- all 21 init commands byte-identical, including per-CS targeting
  (CS0-only: DCDC, POFS0, CMDA4, PWR, EN_BUF, BTST_P, BOOST_VDDP, BTST_N,
  BUCK_BOOST_VDDN, TFT_VCOM; BOTH: the remainder; ANTM@CS0 0x74,
  POFS1@CS1);
- 300 ms post-D/C command settle (= inky `sleep(0.3)`), reset
  1×(30 ms low / 30 ms high) + 300 ms settle, BUSY pulled up and
  active-low during refresh, POF only after BUSY returns high;
- rotate-90-CW + column-600 split + 4-bit pack (hi nibble = even column),
  960,000 B contract — cross-checked vs `show()`, M1 visual-parity gated.

Known deviations (arbitrated toward inky-python where applicable):
SPI 4 MHz (Pico limit) → **use 10 MHz per inky** on XIAO S3; PON settle
= flat 300 ms vs inky's 200 ms busy-wait (harmless, keep); refresh
timeout 60 s → **raise to 65 s per inky**; busy-wait has a fixed 2 s
lead-in instead of inky's two-phase wait (equivalent, keep).

Arbitration rule: **inky-python is the arbiter** for any value in dispute
(Pimoroni-verified); dmellok's code is the base text. Every ported
constant carries dual citations (el133.c:L# / inky_el133uf1.py:L#).

Resolved 2026-10-04 — **option (A): vendor + adapt.** The firmware is an
**AGPL-3.0-or-later** work: dmellok's `el133.c`/`epd_io.c` (with their
headers) are vended into `fw/src/`, `fw/NOTICE.md` records upstream URL,
author, base commit, and our adaptation delta, and the AGPL text ships as
`fw/LICENSE-AGPL.txt`. Modifications stay within the adaptation surface
(rule 6) plus the arbitrated alignments (10 MHz SPI, 65 s refresh
timeout). Other trees keep their own licensing (controller vendor portion
MIT; our additions per their own headers); the AGPL boundary is the
firmware.

### D-020 · Power: 5 V-primary supply, M1 bench adjudicates (2026-10-04)
The PIM774's 40-pin header exposes both 5 V and 3 V3; no public Pimoroni
schematic settles which the 13.3" board consumes. Evidence ladder:
Impression 4" runs on 3 V3 alone (Pimoroni support, forum 20768); the 5.7"
schematic taps the 5 V pin; Waveshare's sibling 13.3" Spectra 6 HAT+ lists
operating voltage **3.3 V/5 V** with onboard voltage translation, refresh
power **< 0.5 W** over 19 s, raw-panel standby < 0.01 µA. Decision: the
battery boost feeds the **5 V pin** (XIAO rides the same rail); the **3 V3
pin is unpopulated by default** behind a Schottky + optional jumper,
populated only if M1 bench testing shows the board requires it. Procedure
and expectations live in `power-budget.md`; M1 freezes the wiring from
measurement, not inference. Either rail mistake is non-destructive
(an unfed rail simply idles), so the risk of proceeding to build is nil.
Owner amendment (2026-10-04): if the bench confirms 3 V3-alone operation,
**Train B** (3 V3-primary, no boost; battery on the XIAO BAT pin and the
XIAO's regulated 3V3 feeding the display's 3 V3 pin — the XIAO carries
all regulation and battery circuitry; zero discrete regulators) is
preferred — see the conditional trains in
`power-budget.md`; the 5 V boost drops from the BOM in that case.
Evidence update (owner, 2026-10-04): the 3 V3-alone premise turned out to
be *inferred*, not measured, and a **buck converter is visible on the
PIM774's 5 V path** — the board takes 5 V and derives its 3 V3 onboard.
Intended function, per owner (same day): the buck exists so the panel's
refresh load draws from 5 V and **cannot overload the host's 3 V3 rail**
(Pi — by analogy the XIAO) that carries housekeeping signals. With that
reading, **Train A closes the design and Train B is dropped**: a
host-style ~500 mA 3.3 V supply was never a credible feed for 13.3"
refresh peaks, so the owner-amendment's condition is void. M1's bench is
now *verification, not adjudication* — confirm the mapping, log idle +
refresh currents; the 3 V3-only run stands for the record. Neither rail is
ever fed concurrently (cross-feed risk into a buck-sourced 3 V3 pin).
Procedures per `power-budget.md`.
Owner reversal (2026-11-03, M1 bench week): the PIM774 schematic (Pimoroni,
dated 28/04/2025; local copy in the user's bench notes — the receipt this
entry lacked is now in hand) **settles the question: the board is
3 V3-primary.** Sheet 2 shows the entire HV generation (VGH ≤ +28 V,
VGL ≤ −21 V charge-pump networks, VDDP/VDDN, TFT_VCOM) sourced from 3 V3
rails, and beside FPC1 the panel's own spec is printed:
`Vdd_3.3v (2.4–3.6) · Avdd_3.3v (2.4–~4.6) · VDcio 3.3v`. The 5 V header
pin is a **pass-through peripheral rail** (10-way GPIO header, Qw-ST UCC),
not panel input. The "buck converter on the 5 V path" cited above was a
misidentification of the charge-pump inductor network. **Consequences:
Train B is reinstated and Train A void** — LiPo → XIAO BAT pin → XIAO
3V3 → PIM774 3 V3 pin; the 5 V pin is never populated; the 5 V sync boost
converter leaves the BOM. Headroom on the XIAO's 3 V3 (refresh ~150 mA
average at 3.3 V per the < 0.5 W anchor vs a ~500 mA part) is verified by
the M1 current log, as originally intended.

### D-023 · Carrier PCB in-house: N8 module + charge + PIM774 plug-in (proposed 2026-11-03)

Owner initiative: replace the off-the-shelf MCU (XIAO, then the
SuperMini candidate) with a first-party carrier PCB built around the
**ESP32-S3-MINI-1-N8** (8 MB flash, no PSRAM — flash restores the
~4-plate ring; the no-PSRAM consequence activates the already-designed
LittleFS row-streaming DTM path, bandwidth-verified by M1 measurement),
**TP4056** (LCSC C16581, ESOP-8, supersedes BQ25101 — JLC library has
TP4056, not BQ25101; owner-approved swap 2026-11-03) 1 S linear
charge: ICHG set by RPROG = 1100/IBAT (formula + 4 kΩ→300 mA table
verified 2026-11-03 against the LCSC/TopPower C16581 datasheet) →
**RPROG = 3.6 kΩ ≈ 306 mA**; TEMP→GND disables the NTC function;
shutdown < 2 µA battery drain at VCC = 0, so the charger is powered
ONLY from VBUS and contributes nothing to the sleep path; VCC/BAT each
bypassed ≥ 10 µF; CE floating = enabled; STDBY#/CHRG# to test points.
**LDO: AMS1117 3.3 V / 1 A** (C6186, SOT-223) USB→3V3 — chosen for
the ~300 mA 3 V3 refresh headroom and cell-less bench bring-up, NOT
for quiescent current: its ~5 mA Iq is USB-paid (LDO sits on the VBUS
path only, unpowered when the cable is out) and is irrelevant to the
25–40 µA battery sleep budget (owner reasoning, 2026-11-03; JLC
alternatives screened: XC6206 0.2 A — over-rated at refresh peak;
LM317 — ancient/high-Iq; rejected). Layout: GND/thermal copper pour
under the SOT-223 tab (worst case 0.51 W at 300 mA / 1.7 V drop).
Schottky-OR battery power path (SS14, C2480: D1 polarity guard,
D2 OR diode — no 5 V distribution rail; PIM774 is 3 V3-primary, D-020),
2×20 header plugging directly into the PIM774 40-pin socket
(jumper-bundle retirement), 5-signal SD slot usable in SPI mode now
(CS=G10, CMD=G26, CLK=G17, D0=G18, D3=G21) and 1-bit SDMMC later
(IO-mux — transport chosen in firmware), USB-C 16P (C2927039) +
5.1 k CC pulldowns + **SMBJ3.3CA** (C19077557) bidirectional clamp on
DPDN (USBLC6-2SC6 ideal but absent from the JLC library — note for
later spins), UART0 debug pads (GPIO43/44), en/boot buttons, status LED
(GPIO48). **Pin map from the SuperMini candidate with TWO corrections:
SWD (prev) moves 15 → 14** — IO15 is XTAL_32K_P and is taken by the
32.768 k crystal (below), which collided with SWD on 15; GPIO14 is
non-strap and in the spare pool, so the move is costless — and
**SD CMD moves G16 → G26** — IO16 is XTAL_32K_N, also consumed by that
same crystal (datasheet v1.2 pads 19/20; the 15-side half was caught at
mapping time, the 16-side half at KiCad net build, 2026-11-03, owner
ruled G26). GPIO26 (module pad 26) is free, non-strap, and sits beside
the SD cluster. Firmware carrier map is thus 1,2,5,6,7,8,9 + 11,12,13,
**14** (zero diff vs SuperMini/XIAO except the prev-button define);
SD = 10, **26**, 17, 18, 21. **Panel status LED → G48** (added
2026-11-03, pin revised 2026-11-04: PIM774 header pin 13 — the pin==BCM rule, extended beyond
the seven SPI signals, is independently re-confirmed on this board's
four nav buttons at 5/6/25/24 by pimoroni/inky main@a426485
`examples/spectra6/buttons.py`, which shares `examples/spectra6/led.py`'s
LED_PIN=13, push-pull OUT HIGH = on, no pull bias; receipt also
`docs/hardware/el133-concordance.md` §1.1). Choice rationale: G48 is the former carrier status-LED GPIO (D5+R6,
retired in the 2026-11-04 hand redraw — the panel LED supersedes it),
so the JPWDN caveat that would have attached to the initial G4
allocation (LOW idles the JTAG domain at reset) is void; carrier-era
only (XIAO does not break out G48). The panel carries a
**1.5 kΩ** LED series resistor (28/04/2025 sheet, owner-confirmed
2026-11-03) — no carrier resistor needed (~2 mA from G4). Carrier
spares: 4, 38-42, 45, 46 (19/20 = USB D∓; 15/16 = 32 kHz crystal;
33-37 on-module flash; 38-42 JTAG cluster; 45/46 strap-adjacent, use
carefully; 22/49/50 not breakout pins on the MINI-1). SuperMini demoted to interim bench unit; XIAO remains the M1
bring-up unit (owned). Risks ranked: LDO thermal (M2, 0.51 W worst
case), streaming throughput (M1), first-spin sequencing, 200 mA-class
alternative rejected for the stated headroom reasons. Cost ≈ $12/unit
all-in vs $5 SuperMini — the premium buys charge-circuit conformance,
mechanical integration, and SD optionality. Supersedes (by
absorption): the deferred charging-circuit and carrier-PCB items, the
SD-expansion lever (BOM), and the N16R8 "future board generation"
path. **Component sourcing policy (owner steer): JLCPCB CDFER library
first** (loaded in KiCad) so assembly is JLC-native; standard KiCad
libs permitted where the JLC pack lacks a part (passives, headers,
USB-C alternatives, microSD slot). **Module integration per the
ESP32-S3-MINI-1 spec v1.2** (Chinese; local copy
`docs/hardware/C2913206.pdf`; English v1.7 exists — re-check at order
time): no 32.768 kHz crystal on the module (fig 7: X1 32.768KHz NC,
load caps C4/C7 NC — verified 2026-11-03) → carrier adds a
**32.768 kHz crystal** (JLC C32346, FC-135R) on IO15/IO16 + 12 pF
load caps (ULP timing; RC-only fallback tolerated per power-budget
note 5); EN RC 10 kΩ/1 µF power-on delay; **module EPAD stitched to
GND** (official Espressif footprint: the 9-center pad cluster
+ corner pads). **Official Espressif KiCad library adopted**
(github.com/espressif/kicad-libraries): ESP32-S3-MINI-1 65-pad
footprint (1–45 functional per datasheet Table 2, 46–60 GND, 61 =
EPAD ×9, 62–65 corners) vendored into `pcb/microframe-carrier/` — no
hand-rolled castellations. Battery connector: **dual option** —
JST-PH 2P (C318884-style 2P; std-lib B2B-PH-K footprint) plus 2×1
2.54 mm header (18650-holder wire), same BAT+/GND nets, both on the
connector side of the polarity-guard Schottky (XT30 rejected,
2026-11-03).

**FINAL carrier pin map — frozen 2026-11-05 from the routed PCB**
(layout-driven re-map by owner during layout; supersedes the
SuperMini-derived provisional map above and the 2026-11-04 G48 LED
allocation). Source of truth: `pcb/microframe-carrier/
microframe-carrier.kicad_pcb` nets (verified pad-by-pad).

| Signal | GPIO (mod pad) | J1/J5/J4 pin |
|---|---|---|
| DISP CS0 / RST / DC / CS1 / BUSY / MOSI / SCLK | 1 / 2 / 4 / 5 / 6 / 7 / 8 (5/6/8/9/10/11/12) | 26 / 27 / 22 / 16 / 17 / 10 / 11 |
| BTN BACK / PREV / NEXT / MENU | 9 / 10 / 12 / 13 (13/14/16/17) | 25 / 24 / 5 / 6 |
| PANEL_LED | **11** (15) | 13 (panel 1.5 kΩ series R, sheet-confirmed) |
| I2C SDA / SCL (Qwiic ×2 + JP2 + socket 2/3) | **17 / 14** (21/18) | J1:2 / J1:3 |
| BCM4 / GP18 | **18 / 38** (22/34) | J1:4 / **J1:18** (panel sheet-confirmed 2026-11-05) |
| EEPROM_WP (J1:12) | 3V3 constant (factory-ID EEPROM write-protect) | J1:12 |
| panel UART RX / TX → console fan-out | 44 / 43 (40/39) | J1:14 / J1:15 |
| SD CS / CMD / CLK / D0 | **47 / 48 / 26 / 21** (27/30/26/25) | J5 2 / 3 / 5 / 7 |
| **CHRG# (charge status)** | **45** (41) | U3:7 → G45 input (added 2026-11-05: firmware mirrors charger state to the panel LED) |
| USB D−/D+, XTAL32K P/N, EN, G0_BOOT, G3 | 19/20, 15/16, 45(mod pad 45), 0, 3 | J4 A6/B6+A7/B7, X1, SW_EN/SW_BOOT |
| 3V3 / GND | rails | J1:1 / J1:38, J5:4/6, J4 A9/B9 |

Spares after final map: **G39, G40, G41, G42, G46** (JTAG-cluster + G46
strap-adjacent; CHRG# consumes G45 under the strap-pin caution).
Layout incidents folded into this map (gate-verified 2026-11-05):
**(a)** VBUS → AMS1117 VIN junction was missing on sheet *and* board
(discovered by netlist audit, ERC-green; fixed same day) — power tree
restored: VBUS = {J4 A9/B9, C2, C3, U2:3, U3:4}; **(b)** SD_CMD landed
on G33 and GP18 on G34 — N8 octal-flash bond (module pads 28/29,
datasheet Table 2 footnote) → dead signals; re-homed to G48/G38;
**(c)** GP18 socket pin corrected to 18 per the panel sheet (was 40);
**(d)** test points removed by owner (probe-on-header policy) — sheet
swept, parity back to zero; J4 vendor-footprint hole-clearance
violations ×2 carried as documented exclusions.

### D-021 · Detection component: BirdNET-Go, not AvianVisitors (owner steer, 2026-10-04)
The detection engine is **BirdNET-Go** — standalone binary, web UI, HTTP API
— installed **as-is** per its own docs, replacing the BirdNET-Pi/AvianVisitors
appliance because its model and pipeline are more current. Effects:
- **D-014 superseded.** AvianVisitors (software) is retired outright —
  collage, atlas overlays, and admin UI included; the frame never needed
  them (plates-only, D-016). Its **hardware CAD is kept** as the enclosure
  geometry seed (D-017, now reference-only).
- **Patch ① (bespoke BirdNET-Pi observer) withdrawn.** Upstream
  inky-bird-frame already ships a first-class **BirdNET-Go provider**
  (`birdnet_go_url` in discovery config): one bounded read-only
  species-summary request per observation refresh, the server's detection
  policy and false-positive state remain authoritative, fresh detections earn
  their priority display turn. Component coupling is upstream's own — no
  bridge code of ours.
- The standing patch set is now **② AI backend seam + ③ folded microframe
  display node** (D-015/D-018). The station runs two services: BirdNET-Go
  (as-is) + the owned controller.
- **M4 pins** the BirdNET-Go version, mic device, species/locale filters, and
  API endpoint at install time; the provider is exercised against the live
  service, not a fixture.
- **Install is piecewise (owner steer).** BirdNET-Go is **already
  installed** on the station — nothing in our flow provisions it (and
  notably nothing in IBF's installers does either: the birdnet references
  live only in the greenfield two-computer guide `docs/installation.md`,
  which even flashes a display Pi). The IBF side installs **from our
  vendored tree using IBF's own unmodified**
  `deploy/install-controller-systemd.sh` (emits controller service +
  schedulers); upstream's display-node install steps are skipped per D-018
  — the microframe firmware replaces them.
Dividend: one bespoke patch eliminated, no SQLite coupling, no fixture-DB
testing — detection rides upstream's supported path.
### D-022 · Verification discipline: no assertions without cited backing (owner steer, 2026-10-04)
Trigger: successive pre-flight assertions invented without source (“dual CS
⇔ /dev/spidev0.1 must exist”, the `i2c0` dtparam name, `[all]` section
semantics) each costing live reboot cycles on the station; one of them was
a phantom that held DETECT at FAIL while the hardware was already correct.
Owner ruling: **everything gets verified even if it takes longer — done
once.** Rules for this repository:
1. Every factual assertion in code (gates, diagnostics, contracts) and in
   docs carries a citation: pinned reference source (file:line, e.g.
   `reference/inky/inky/inky_el133uf1.py`), an official vendor document
   (page/URL), or a measurement on this project's hardware (logged
   output / photo / RESULT.md line).
2. Where a source cannot be read or the answer is unknown: **instrument,
   don't assert** — emit labelled NOTE/HINT probes; never wire an
   unverified claim into a pass/fail gate.
3. Gates enforce only the grounded contract. For the 13.3" driver as of
   2026-10-04 (verified against the pinned clone and/or live):
   - /dev/spidev0.0 is the *sole* spidev device —
     `_spi_bus.open(0, cs_channel)`, channel 0 on this wiring
     (inky_el133uf1.py L172-174, L222-227);
   - both chip selects run as software CS via gpiod on GPIO26/16
     (L200-209; the panel constructor enforces strap availability
     itself, so the pre-flight defers to it rather than re-probing);
   - the EEPROM probe is `SMBus(1) @0x50` (eeprom.py; variant 21 =
     “Spectra 6 13.3 1600 x 1200 (EL133UF1)” — responded live on
     birdie.local 2026-10-04, `INIT AUTO` in the 18:04 run);
   - `set_image(image, saturation=0.5)` has **no dither parameter**
     (L361-399; Floyd–Steinberg applied internally, remap
     [0,1,2,3,5,6]); `show(busy_wait=True)` packs per L332-354.
4. Visual acceptance is the photographed baseline (the port-parity
   reference), never a predicted colour.
Consequences already applied: the spidev0.1 requirement was removed
from the pre-flight (phantom); the boot config follows Pimoroni's
canonical spec from their pyproject `[tool.pimoroni]`; `render()` calls
`set_image(img)` canonically.

### D-023 · AI backend: owner’s local LLM stack on monster (route + capability mapping) (2026-10-06)

Owner ruling (2026-10-06): the station AI backend adapts to the owner’s **local LLM
stack** — llama-swap on `monster` (192.168.3.96), OpenAI-compatible at
`http://192.168.3.96:8080/v1`, LAN-reachable from birdie.local (no WAN exposure).
Cloud image-API routes are closed (cloud imagegen route vetoed same day; Claude
cannot natively raster-generate as of 2026-03).

Measured facts (live probes, 2026-10-06, logged in `station/eval/`):

1. **Auth**: any non-empty Bearer token is accepted (placeholder keys suffice);
   secret hygiene still keeps a per-service token in the sibling env file, never
   config.toml (repo policy). Catalog + per-model modality/status: `GET /v1/models`.
2. **Profile pass** (JSON research → `parse_species_profile`): `Qwen3.8` with
   `reasoning_effort: "low"` (accepted natively; 1,719 reasoning tokens on the
   profile task) and **guided decoding** via `response_format` json_schema carrying
   the upstream `PROFILE_SCHEMA` (accepted server-side). The upstream shape contract
   is enforced on the codex path by `--output-schema` (codex_runner.py L241, L213);
   guided decoding replicates that mechanical enforcement — the validator is
   unchanged. Result: Downy Woodpecker profile **passed** the real
   `parse_species_profile` (32.5 s; 2 independent allowlisted sources:
   allaboutbirds.org + audubon.org; 6 field marks; 4 palette entries) —
   `station/eval/artifacts/profile-low.json`. Thinking-off degraded this task
   (agentic preamble, no JSON) — thinking must stay on, effort-capped.
3. **Review pass** (vision): `Qwen3.8` accepts `image_url` content blocks and
   judges a controlled 32×32-quadrant stimulus correctly in both thinking modes
   (0.4 s thinking-off / 1.1 s on, both correct). The catalog’s declared metadata
   says `text->text`; the declaration is wrong — behaviour wins.
4. **Plate pass** (raster): three engines compete for one image VRAM slot:
   `comfyui-flux` (FLUX.1-dev fp8, txt2img only; measured OK — 1024², 28 steps,
   141.2 s incl. swap-in), `sensenova-u1` (**verified on hardware per owner**),
   and `sensenova-infographic` (V3 finetune; weights provisioned by owner
   2026-10-06 after our probes surfaced the missing-weight error). Engine
   adjudication is deferred to the plate-matrix run + owner visual review —
   not decided ahead of evidence.

Open facts (labelled, not gated — D-022 rule 2):

- **OF-L1 · No live browsing in the profile pass.** Qwen3.8 on this stack has no
  tool access and searxng is an Open-WebUI-internal sidecar; research is
  parametric recall of stable allowlisted URLs. Structural gates (≥2 sources,
  ≥2 independent allowlisted domains) stay deterministic; semantic fidelity of
  recalled facts rests on common-species coverage, the vision review pass, and
  owner spot-audits of cached profiles. Follow-up candidate: Qwen3.8 ships a
  tool parser (`qwen3_xml`) — wiring searxng as a search tool would restore live
  sourcing (stack-side change, owner’s call).
- **OF-L2 · Declarative metadata lags live state.** Repo docs claim the image
  models were removed while the live catalog carries three of them; the catalog
  declares Qwen3.8 text-only while it is vision-capable. Consequence: the backend
  trusts live probes (`/v1/models`, capability tests), never static declarations.
- **OF-L3 · Transient 404 windows during llama-swap redeploys.** Hit twice in
  this session (owner confirmed live updates mid-evaluation). The backend retries
  image jobs; deployments avoid the nightly generation cycle.
- **OF-L4 · Reviewer/profile same-model correlation.** One parametric model on
  both sides risks shared blind spots; mitigations: reference photos + iNaturalist
  taxon context in both prompts, and owner audit. Early evidence is favourable:
  the vision review of the first three plates (2026-10-06, station/eval
  review-t{4,5,6}) caught every defect visible to the naked eye — garbled prose,
  wrong red on the face/venter, wrong wing pattern in the inset, a chimera
  species, unit typos ("≈10–34 cm") and spelling slips — and its
  `correction_findings` are directly consumable by the image-edit channel.
- **Resolved 2026-10-06: image-edit route.** `POST /v1/images/edits` is
  proxied through llama-swap to the U1 adapter (live job t7: 240 s incl.
  swap-in, 50 steps). The edit pass repairs large text blocks and targeted
  local defects while preserving layout/specimen (non-regression holds),
  but fine-grain small text (bullet lists, ruler ticks) converges only
  probabilistically — hence `[local_stack].edit_capable = true` is set, and
  fine-text legibility remains an open QUALITY question, not a capability
  one. **Owner green-lit the deterministic text-compositing route on
  2026-10-06** (see station/eval/EVAL_RESULTS.md wave 3/4): the plate
  becomes a fixed partition (text column | specimen zone | ruler | palette
  dock); the image model is confined to the specimen zone; all text panels
  are set by a deterministic compositor from the *validated* profile;
  decorative insets are dropped from the contract (they are where the
  model manufactured the persistent mirror-beak head defect the machine
  review missed — an OF-L4 data point).

Config surface (implemented with the seam, 2026-10-06): `[controller]
backend = "local"` + `[local_stack] base_url / token_env / chat_model /
image_model / effort / image_size / image_steps / edit_capable /
timeout_seconds`; prompt texts and `PROMPT_VERSION` discipline and all
upstream validators unchanged. The seam landed in the vendored tree as
patch ② (`station/controller/src/inky_bird_frame/backends.py` + marked
hunks in `config.py` / `controller.py`; 21 mocked-transport tests in
`tests/test_backends.py`; both backends funnel through the same upstream
parsers). `edit_capable` stays false until the stack's `/v1/images/edits`
route is verified live; engine selection is the plate-matrix verdict.

### D-024 · Species generality is a hard constraint (owner steer, 2026-10-06)
Every stage of the plate pipeline must be **parameterized by species via the
validated profile**, so the identical code path plates *any* species the
station detects. Downy woodpecker is the first validation instance, not a
design center. Concrete consequences:
- **Prompts are templates** `plate_prompt(profile, conditioning)`: no
  species-specific literals in code or prompt files. Anatomy clauses (bill
  proportion, back stripe, coverts pattern, red-placement) come from profile
  fields (`field_marks` / diagnostic clauses), which the reviewed-profile
  stage must therefore populate richly enough to drive generation, not just
  review.
- **Reference harvest is a procedure, not a curation event.** Given a taxon
  id: iNat research-grade pagination → dimension filter → medium-screen →
  *vision-scored element suitability* (existing Qwen3.8 vision channel, JSON
  schema: full-body / head-bill / wing-pattern / posture, clarity, license)
  → select per element → fetch large/original → manifest with license +
  role. Commons fallback with the same scorer. **Degraded mode:** if
  suitability never clears threshold, proceed unconditioned (parametric
  clauses only) and say so in the ledger — the plate must still ship.
- **Compositor consumes profile geometry** (length mm → dual-scale bounds,
  plumage colour regions → palette stamps, measurements table, behavior text);
  zero species constants (Downy's 6″‖15 cm etc. are *data*, asserted in the
  golden fixture, not baked in).
- **Gate is already species-neutral** (four scores + location_free +
  profile-grounded corrections) — no change; reviewers receive whatever
  references the harvest produced for the species in question.
Reason: the station meets dozens of species per season; a Downy-fitted
pipeline would be a prototype, not a product.

### D-025 · Plate grammar wave 5.2 + LLM "reword to fit" (owner rulings, 2026-10-06)
Owner layout revisions (supersede the wave-5.1 zone plan) and the text-fit
mechanism, all species-neutral (D-024):
- **Title / scientific / family centred on the page** (not the specimen zone).
- **Behavior relocates to the upper right** — left of the scale strip,
  below the title, flowed around the illustration (River engine, bounded
  to its zone; cream ink over dark plumage as before).
- **Wing/head studies are ~31% of page width each (~66% combined)** and are
  CUT FROM THE ILLUSTRATION'S OWN GROUND BY INK-SILHOUETTE SEGMENTATION
  (adaptive border-median ground, linear alpha ramp, grow+feather) so they
  blend into the plate. Compositing only — never re-interpreted by the model.
  **Their silhouettes additionally define where the MAIN IMAGE MUST NOT
  DRAW**: the compositor audits hero ink inside the study zones and warns
  (prototype advisory); the exclusion contract moves into the hero prompt at
  phase 2 so an infringing hero is caught at generation time.
- **Palette stamps drop their labels** and lay out as a **2-column, 2-3 row
  grid BELOW the gauge** (third row only when >4 colours; >6 is a data
  error — fail loud, cf. scale_bounds).
- **Inter-section breathing room is at least 1.5 line heights.**
- **A section that will not fit is REWORDED BY A LANGUAGE MODEL — no
  mechanical trimming, no ellipsis** (owner wording). Mechanics: Qwen3.8 via
  the ratified recipe (reasoning_effort low + json_schema); deterministic
  validation gates (must fit the budget; ellipsis forbidden; every
  number/unit token of the original preserved verbatim; length bounded to
  0.4-1.0× original; one informed retry; then RewordError — no plate ships
  with guessed or truncated text). Accepted rewords are cached keyed by
  (model|section|text|style|face|pt|width|lines) so renders stay
  byte-identical on repeat; all model I/O is journaled to
  `artifacts/reword-log/` and changes annotated in the plate's
  `*.reword.json` (D-022 audit trail). Downy's text fits as-written today,
  so the mechanism is latent — dense profiles of OTHER species are its
  stress case (D-024).
Consequence: the `station/eval/plate/` package shape (constants / fonts /
layout / imaging / chrome / text_panels / reword / compose) IS the phase-3
production promotion shape (`plate_compose.py`), not throwaway scaffolding.

### D-026 · Wave 5.3 — owner adjudications + study-zone repairs (2026-10-06)
- **Caveat (variable-weight hand script) is the face of record** for plate
  lettering (owner's pick from the caveat/kalam pair shown in the W5.2
  preview).
- **Studies must "use the available space"** (owner: "much too small"):
  bottom band grown to y 0.830-0.958 H — the subjects were height-clamped
  at the old 260 px band; horizontal placements kept verbatim (owner:
  "placements are right"). Left-column floor rises with the band (0.826 H);
  `fit_pen` absorbs the rest for denser profiles (D-024).
- **Silhouette cutout gains interior HOLE-FILLING** (background flood-filled
  from the image border; enclosed ground-tone regions stay subject). Fixes
  the owner-reported erosion where the head study's white throat/crown —
  legitimately near-paper-tone — was punched out as ground and the hero's
  branch showed through.
- **Soft hero-carve beneath the studies** (`carve_zone`: feathered elliptical
  pocket composited 86% toward plate paper; margins 26 px wing / 44 px head
  — "more space around the head"): the breathing-room pocket that is the
  compose-level embodiment of "the silhouette marks where the main image
  must not draw", until the phase-2 hero prompt owns the exclusion. Runs
  AFTER the zone audit so contract violations still surface.
Goldens: 30/30 at landing (wave 5.4 supersedes: carve rescinded, carve-pocket
golden removed — carve survives in git history only).

### D-027 · Wave 5.4 — reference-scale studies + collage ruling (2026-10-06)
- **The upstream REFERENCE PLATE is the scale yardstick** (owner supplied it:
  "compare with this for relative scale"). Its studies run ~19% of page
  height, down to near the bottom edge, uncaptioned. Shipped: band
  y 0.780-0.975 H (wing study now ~500x460 px — matches the reference's
  ~30%W x 19%H), same horizontal placements as waves 5.2/5.3 (owner:
  "placements are right"), captions REMOVED (reference parity), left-column
  floor raised to 0.770 H with `fit_pen` absorbing the density delta (D-024).
- **Collage ruling (owner)**: the hero's tail grazing the gauge strip is
  "aesthetically pleasing"; hero ink grazing the study zones is alive, not
  a defect. Consequences: no forced-exclusion clause anywhere; the zone
  audit was demoted from WARN to an INFORMATIONAL note ("collage intent");
  the phase-2 hero prompt steers composition but carries no zone-clearing
  obligation.
- **`carve_zone` rescinded** (owner: "reads as too artificial on a page that
  otherwise looks almost handmade"). Function, constants, compose wiring and
  golden all removed.
- **Segmentation robustness** (own QA catch: card-like halo around the wing
  paste): `bg_color` now takes the border ring's BRIGHT CLUSTER (the true
  paper) instead of a bare median — edge vignette stops dragging the ground
  estimate; silhouette threshold lo 12->22 (safe because hole-fill, not the
  distance ramp, now protects interior light plumage; the `hi` ramp param is
  retired). Known residual on LEGACY t12 assets only: a faint leftover halo
  on the wing study (the asset's own vignette) — killed at the source by the
  phase-2 transparent-ground regens.
Goldens: 29/29 (carve test removed; all other anchors stable under the new
geometry).
Rider — exact paper (owner, 2026-10-06): the soft handmade-paper mat around
the studies is KEPT (owner: a border "I rather like"), but its colour must be
_EXACTLY_ the page's. Shipped `match_paper`: per-channel multiplicative
white-balance (256-entry LUTs, deterministic) transferring the study's own
paper onto the plate's page colour, applied in `paste_study` BEFORE
segmentation — pure paper pixels land exactly, ink stays ink, midtones warm
into the page palette (classic tone unification). Supersedes the old 7%
`tint` blend (param retired). Forward-compatible: pre-alpha studies
(production transparent-ground regens) receive the same RGB recolour with
their alpha honored as-is. The legacy t12 vignette residue now falls inside
the page palette (subdued, warm) instead of off-tone. Golden +1 (exact
ground transfer, ink preservation, determinism) -> 30/30.
Rider 2 — threshold regime + band to the page edge (owner, 2026-10-06):
"the cutout started removing portions of the head again" + "still a lot of
space between the studies and the bottom of the page". Findings: (a) band
extended to y 0.984 H — studies hug the page bottom, as in the reference.
(b) Segmentation settled on the GRADED RAMP (12..44): the binary attempts
bracket both failure modes — lo=22 makes faint contour transparent so the
enclosure flood LEAKS and eats head/neck interiors (the owner-visible
erosion); lo=10 paints the study's paper texture (deviations >10) opaque —
a hard card with its PNG border visible. With the ramp, faint pencil earns
graded partial alpha: nonzero (which BLOCKS the flood, so interiors
survive) yet transparent enough to blend — and because the ground estimate
is true paper and the study is recoloured to the exact page colour, any
residual veil sits inside the page palette. Golden +1 (faint-contour leak
regression test, empirically verified to collapse under the old lo=22)
-> 31/31.

### D-028 · Compositor freeze + flat-ground generation contract (2026-10-06)
- **COMPOSITOR FROZEN** (owner: "we might be hyperfocusing on fixing this
  with images generated with suboptimal parameters, so we should stop
  doing that"). Waves 5.2-5.4f define the production shape: zones (band
  y 0.780-0.984 H, uncaptioned), Caveat face, silhouette cut (graded ramp
  12..44 + boundary hole-fill + true-paper estimation), exact page
  recolour (match_paper), shrink-wrap (tight_crop escalating-detach
  rule), label-free stamp grid, zero-based dual scale, reword-to-fit
  protocol — 33/33 goldens. No further asset-compensation iterations in
  the compositor; the defensive machinery stays dormant-capable for
  legacy/marginal assets (D-024), that is its whole remaining job.
- **FLAT-GROUND GENERATION CONTRACT** (owner: "tell the generator not to
  texture the background at all (or make it alpha=0)"): ALL plate art
  (hero + studies) generates on a PERFECTLY FLAT, UNIFORM, UNTEXTURED
  ground — solid colour #FAF7F0 (PAPER_BASE = 250,247,240). No paper
  grain, mottle, vignette, shadow, edge darkening or gradient; the
  colour must be identical at the outermost pixels; the subject does not
  touch the canvas edges. True transparency (alpha=0 ground) is preferred
  where the pipeline supports it; flat solid is the portable fallback.
  With flat ground, segmentation and autocrop become analytically
  trivial — every wave-5.4 defence (cluster ground, threshold
  escalation, recolour) degrades to an inactive safety net.
- **Gate precondition `ground_flat`** (deterministic, species-neutral,
  PIL-cheap): border-ring luminance sigma and corner-patch vs
  central-ground delta below calibrated limits (initial: sigma <= 4,
  delta <= 6; calibrate on the first contract-clean asset). Fail -> one
  auto-retry with the strengthened reminder, then the degraded-tier
  handling used by the reference-harvest procedure. The contract is thus
  ENFORCED by the gate, not merely wished by the prompt. Hue correctness
  is match_paper's job (tolerant); flatness is the gate's job (strict).
- Legacy t12 residue (soft page-palette lift around the wing study) is
  deliberately NOT chased: phase-2 regens under this contract supersede
  it.
- Rider 3 — HERO PAPER EXEMPTION (owner, 2026-10-06, mid-phase-2): "restore
  the watercolor-paper-like background and subtle vignette to that [hero]
  generator specifically". The flat-ground contract therefore BINDS THE
  STUDIES (wing/head) ONLY. The hero generates on a softly textured
  watercolor-paper ground: warm cream with gentle fibre mottling and a
  SUBTLE darkening vignette toward the outer edges (quiet, tonal; no
  stains/dirt/frames). Rationale: the hero's ground IS the plate's page
  substrate — the compositor derives the page tone from it (bg_color),
  and match_paper transfers study grounds onto it — so the hero's texture
  is the handmade page itself, while flat study grounds cut seamlessly
  into it. Consequences: `ground_flat` scopes to studies (heroes get
  descriptive, ungated metrics in gen logs, contract-tagged); the grid
  runner is contract-aware (`paper` vs `flat` per job) with a per-subject
  filter; hero jobs re-run under the paper contract (the mid-grid flat
  versions are preserved in git history).

### D-029 · Pin maps corrected; carrier spin-1 must not be ordered (2026-12-23)
Two errors in the 2026-11-03 "frozen" map, found before first wiring:
- **Panel side**: BCM numbers were taken as physical header positions. PIM774
  is a standard Raspberry Pi 40-pin header (evidence: concordance §1.1).
- **XIAO side**: D0..D10 are GPIO 1,2,3,4,5,6,43,44,7,8,9, not 1,0,2,..,10.
Corrected map: `components/microframe/epd_io.h`, wiring table in `fw/README.md`.
Consequence for the carrier PCB (D-023): J1 carries the same numbering error
(for example MOSI on pin 10, panel GND only on pin 38, which is BCM20), so
the panel cannot work with it. The battery path is also broken: series diode
D1 sits between the cell and the charger/load node, so charge and discharge
cannot both flow. D2 (BATT to 3V3) also appears reversed: SS14 pad 1 is the
cathode and sits on BATT. All three need a respin.

### D-030 · Microframe pipeline as built (2026-12-23)
- **Acknowledge by poll, no event route.** The frame sends the checksum of the
  plate on its panel (`last`) and the sequence number of the last offer it drew (`drawn`)
  in the manifest request. The controller commits rotation state only when one
  matches the current offer, otherwise it offers the same plate again. This replaces `POST /v1/micro/event`, which would need
  a second Wi-Fi connection after every refresh. Cost: the display-success
  heartbeat arrives one poll late.
- **Raw flash slots instead of LittleFS.** Four 940 KiB slots with an index in
  NVS. A plate is memory-mapped and streamed straight to the panel.
- **USB console for settings.** No on-panel menu: each menu step would cost a
  ~30 s refresh. Quiet hours and NTP are not built.
- **Staleness alert:** `rotation_minutes` in `station/deploy/config.toml` must
  equal the frame's poll interval (alert after three times that value).

### D-031 · Frame firmware becomes an ESPHome component (2026-12-23)
- **Decision (owner):** ESPHome provides Wi-Fi credentials, fallback hotspot,
  wireless updates, logs and Home Assistant entities. `components/microframe`
  keeps the panel driver, controller protocol, plate ring and cycle. The Arduino
  firmware and its USB console (D-030) are removed.
- **Own panel driver, not ESPHome's `t133a01`:** it differs from inky:
  `PSR` second byte 0x69 (inky 0x6B), `DRF` 0x01 (inky 0x00), and it does not send
  0x30, 0x03 or 0xA4 (ESPHome 2026.12.2, `epaper_spi_t133a01.cpp`). Inky is the
  arbiter (D-019).
- **ESPHome's `deep_sleep` does the sleeping**, so Home Assistant treats an absent
  frame as asleep. The component sets the duration, pin holds and button wake.
- **Stay awake is a Home Assistant helper**, read at each poll: a switch on the
  frame could not be changed while it sleeps.
- **Cost:** up to 10 s more radio time per poll waiting for Home Assistant, the
  full 10 s when Home Assistant or the helper is missing. Not yet measured.
- **Flash:** two 1.9 MB app slots, NVS, and the same four 940 KiB plate slots.
- **On a computer's USB port (owner):** the frame never sleeps and keeps Wi-Fi on
  during redraws, an exception to the D-020 radio rule. Average load fits the
  ~500 mA regulator (`power-budget.md`); refresh peaks are unmeasured, but a
  redraw with the setup hotspot running completed normally (2026-12-23). A plain USB
  charger is not detected and counts as battery.

### D-032 · Composited plates and sourced facts in the local backend (2026-12-23)
- **Decision (owner):** plates are composited: qwen-image paints only the bird, a wing
  and a head, and code sets all lettering, the ruler and the swatches. Approved from
  the White-crowned Sparrow, Virginia Rail and Trumpeter Swan plates. Chat model:
  Qwen3.8-Flash-Next.
- **The compositor lives in the controller** (`inky_bird_frame/plate`); `eval/plate`
  and `eval/fonts` are links to it.
- **Facts are checked, because the local model cannot browse** and cited pages it had
  not read (sparrow length 13-18 cm; Audubon prints 15-16). The controller downloads the
  Audubon, Wikipedia and Animal Diversity Web pages. A measurement's numbers must stand
  together on one page and its US and metric values must agree (Audubon's swan wingspan
  is a misprint). Every other statement needs a quote that is on a page. This proves the
  quote exists, not that it was read correctly.
- **White birds** are cut out by their drawn outline: their plumage has the paper's colour.
- **The public collection comes first**: birds it already has are copied, not drawn.
