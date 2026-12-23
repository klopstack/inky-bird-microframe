# EL133UF1 driver concordance — inky · base · fw

D-019 conformance artifact for the `fw/` port (D-022: every value traced).
Three texts, one contract:

| Text | Role | Location |
|------|------|----------|
| **inky** | **ARBITER** — Pimoroni `inky`, `inky/inky_el133uf1.py`, MIT, commit `29e1af8` (`reference/SNAPSHOT.md`) | `reference/inky/inky/inky_el133uf1.py` |
| **base** | **PORT BASE** — dmellok `el133-pico-driver`, AGPL-3.0, commit `8a1691c` (vendor+adapt, D-019) | `reference/el133-pico-driver/{src,include}/` |
| **fw** | **THIS PORT** — ESP32-S3 (XIAO), AGPL-3.0-or-later | `components/microframe/{el133,epd_io}.{c,h}`, `test_patterns.cpp` |

Where base and inky disagree on a *value*, inky wins (D-019 rule 2); each
such case is flagged below as **arbiter-over-base**. Structure/logic follows
base unless stated otherwise.

Mechanical verification of the init sequence (not eyeballing):
`python3 scripts/conformance/check_init_conform.py` — re-run after any edit.
Last run: **PASS, 2026-10-04.**

---

## 1. Transport

| Property | inky (arbiter) | base | fw |
|---|---|---|---|
| SPI clock | **10 MHz** — L227 `max_speed_hz = 10000000` | 4 MHz — `el133.c` L23 | **10 MHz** — `el133.c` L43 (**arbiter-over-base**) |
| SPI format | spidev defaults, mode 0 (never set explicitly in inky)¹ | mode 0, 8-bit, MSB first — `epd_io.c` L19 | mode 0, 8-bit, MSB first — `epd_io.c` L21-29 (explicit; corroborated: `reference/esp32-el133` README "Standard 4-wire SPI") |
| Chip select | software CS via gpiod² — L208-209 (map), L412-415 (assert), L425-426 (release) | software CS via GPIO — `epd_io.c` L31-36, L58-66 | software CS via GPIO — `epd_io.c` L45-49, L89-97 |
| CS idle level | HIGH (`Value.ACTIVE`) — L214-215 | HIGH — `epd_io.c` L35 | HIGH — `epd_io.c` L45-49 |
| DC idle level | LOW (`Value.INACTIVE`) — L216, L427 | LOW — `epd_io.c` L23 | LOW — `epd_io.c` L39, L114 |
| RST idle level | HIGH — L217 | HIGH — `epd_io.c` L24 | HIGH — `epd_io.c` L40 |
| BUSY | input, **pull-up** — L218 | input, pull-up — `epd_io.c` L26-28 | input, internal pull-up — `epd_io.c` L42 |
| D/C→clock command settle | **300 ms** after DC low — `_send_command` L417-418 | **300 ms** (`S` macro) — `el133.c` L18 | **300 ms** — `el133.c` L34 |

¹ inky relies on the OS spidev default (CPOL0/CPHA0); the base text sets it
explicitly. Both are 4-wire standard SPI (mode 0). See open fact OF-4.
² inky opens ONE spidev device (`SpiDev()` L223, `open(0, cs_channel)`
L225); the PIM774 "second chip select" is a GPIO, never a second spidev
device (phantom `/dev/spidev0.1` incident — `scripts/preflight/RESULT.md`).

### 1.1 Pins — panel side (unchanged by this port)

Panel-side contract (PIM774 40-pin header, BCM numbers), inky L39-47:
RST=27 · BUSY=17 · DC=22 · MOSI=10 · SCLK=11 · CS0=26 (left half) ·
CS1=16 (right half). The base text runs it from a Pico wired GP26/GP16
(`el133.c` L14-16); fw drives the **same panel pins** from XIAO GPIOs.

**Header correction (2026-12-23, D-029).** The 2026-11-03 finding that each
signal's BCM number equals its physical header position was wrong. PIM774 uses
the standard Raspberry Pi 40-pin layout: MOSI=19, SCLK=23, CS0=37, CS1=36,
DC=15, RST=13, BUSY=11, buttons A/B/C/D=29/31/22/18, LED=33, 3V3=1/17,
5V=2/4, GND=6/9/14/20/25/30/34/39. Evidence: the inky source annotates
BCM27/17/22 as PIN13/11/15 (L39-41); `examples/spectra6/buttons.py` says
"PIN29, PIN31 ... correspond to GPIO05, GPIO06 ... not the header pin
numbers"; and the 2026-10-04 pre-flight rendered with the panel on a Pi's
40-pin header using those BCM numbers, which only works with this layout.

### 1.2 Pins — fw side (corrected 2026-12-23, D-029)

See `components/microframe/epd_io.h` and the wiring table in `fw/README.md`. The 2026-11-03
frozen map assumed XIAO D0..D10 = GPIO 1,0,2,3,..,10; the real order is
1,2,3,4,5,6,43,44,7,8,9 (arduino-esp32 `variants/XIAO_ESP32S3`).

## 2. Reset + settle

| Step | inky (arbiter) | base | fw |
|---|---|---|---|
| RST LOW | 30 ms — L230-231 | 30 ms (arg) — L26 | 30 ms — `el133.c` L46 |
| RST HIGH | 30 ms — L232-233 | 30 ms (arg) — L26 | 30 ms |
| Settle | `_busy_wait(0.3)` — L235 | fixed 300 ms — L26 | fixed 300 ms (equivalent: with BUSY high/idle, inky's `_busy_wait` sleeps the full timeout — L266-273) |

Base/fw call `epd_reset(1, 30, 30, 300)` (impl: base `epd_io.c` L38-45;
fw `epd_io.c` L51-58); inky performs the same steps inline at L230-235.

## 3. Init sequence — 21 commands

Machine-verified byte-identical (command code, CS mask, data payload) across
all three texts — `scripts/conformance/check_init_conform.py`, PASS 2026-10-04.

| # | Register | Cmd | CS | Data bytes | inky | base | fw |
|---|---|---|---|---|---|---|---|
| 1 | ANTM | 0x74 | CS0 | 00 0C 0C D9 DD DD 15 15 55 | L238 | L50 | L70 |
| 2 | CMD66 | 0xF0 | BOTH | 49 55 13 5D 05 10 | L240 | L51 | L71 |
| 3 | PSR | 0x00 | BOTH | DF 6B | L241 | L52 | L72 |
| 4 | DCDC | 0xA5 | CS0 | 44 54 00 | L242 | L53 | L73 |
| 5 | PLL | 0x30 | BOTH | 08 | L243 | L54 | L74 |
| 6 | CDI | 0x50 | BOTH | 37 | L244 | L55 | L75 |
| 7 | TCON | 0x60 | BOTH | 03 03 | L245 | L56 | L76 |
| 8 | POFS | 0x03 | CS0 | 00 C0 03 A8 | L247 | L57 | L77 |
| 9 | POFS | 0x03 | CS1 | 00 C0 03 9A | L248 | L58 | L78 |
| 10 | AGID | 0x86 | BOTH | 10 | L250 | L59 | L79 |
| 11 | PWS | 0xE3 | BOTH | 22 | L251 | L60 | L80 |
| 12 | CCSET | 0xE0 | BOTH | 01 | L252 | L61 | L81 |
| 13 | TRES | 0x61 | BOTH | 04 B0 03 20 | L253 | L62 | L82 |
| 14 | CMDA4 | 0xA4 | CS0 | 03 00 01 03 00 03 00 00 00 | L255 | L63 | L83 |
| 15 | PWR | 0x01 | CS0 | 0F 00 28 2C 28 38 | L256 | L64 | L84 |
| 16 | EN_BUF | 0xB6 | CS0 | 07 | L257 | L65 | L85 |
| 17 | BTST_P | 0x06 | CS0 | E0 20 | L258 | L66 | L86 |
| 18 | BOOST_VDDP_EN | 0xB7 | CS0 | 01 | L259 | L67 | L87 |
| 19 | BTST_N | 0x05 | CS0 | E0 20 | L260 | L68 | L88 |
| 20 | BUCK_BOOST_VDDN | 0xB0 | CS0 | 01 | L261 | L69 | L89 |
| 21 | TFT_VCOM_POWER | 0xB1 | CS0 | 02 | L262 | L70 | L90 |

Constant values (register → code) from inky L39-89 (`EL133UF1_*` block);
base uses literals, fw uses the same literals (auditable per-table above).

## 4. Frame contract, geometry, painting

| Property | inky (arbiter) | base | fw |
|---|---|---|---|
| Native geometry | 1600×1200 landscape (`_RESOLUTION`, `show()` L332 ff.) | `el133.h` L18-20 | `el133.h` (ported) |
| Transform | `rot90(region, -1)` — L347 (after default-off `v_flip`/`h_flip` L338-342) | "rotate 90 deg CW into portrait" — `el133.h` L4-10; `frame_row` L101-117 | `frame_row` L141-153 (VERBATIM from base) |
| Controller split | column 600: `region[:, :600]` / `region[:, 600:]` — L348-349 | base 1199 (left) / 599 (right) — `el133.c` L110 | same — `el133.c` L146 |
| Packing | even index → high nibble: `((buf[::2]<<4)&0xF0)\|(buf[1::2]&0x0F)` — L351-352 | "high nibble = even column" — `el133.h` L16-17 | same, in `frame_row` L149-151 |
| Pixels per half | 600×1600 = 960,000 px → 480,000 B packed | 300 B × 1600 rows — `el133.c` L89-95 | 300 B × 1600 rows — `el133.c` L123-129 (pattern) / L169-177 (halves) |
| Total SPI payload | 960,000 B per full refresh | 2 × 480,000 B | same (contract: `docs/architecture.md` "Frame buffer format") |
| Palette codes | remap `[0,1,2,3,5,6]` (code 4 unused) — `set_image` L361-399 | `el133.h` L26-33 | `el133.h` enum |
| Mapping invariant | — | portrait (i,j) ↔ landscape (row = base − j, col = i) — `el133.c` L101-104 | identical — `el133.c` L135-140 (provenance comment) |

Half assignment (left half → CS0, right → CS1): inky `_update` sends
`buf_a` (cols 0–599) to `CS0_SEL`, `buf_b` to `CS1_SEL` (L312-313) —
consistent with base `cs_m`=GP26/left (`el133.c` L14, L110). Verified by
pre-flight photo 2026-10-04 (bands 0-1-2-3-5-6 in logical order,
`scripts/preflight/RESULT.md`). Byte-exact SPI-stream parity vs inky remains
the M1 golden test (open fact OF-1).

## 5. Stream + refresh cycle

Sequence: init (above) → DTM stream both controllers → PON → DRF →
wait-ready → POF. (inky wraps the same in `_update` L306-322; base/fw in
`el133_show_*`.)

| Step | inky (arbiter) | base | fw |
|---|---|---|---|
| DTM begin | cmd 0x10 (EL133UF1_DTM) — L312-313, const L59 | 0x10 — `el133.c` L89/L93 | 0x10 — `el133.c` L123/L127 (pattern), L169/L174 (halves) |
| Per-half payload | 480,000 B — derived L348-352 | 300 B × 1600 — L89-95 | 300 B × 1600 — L124 / L128 |
| PON | 0x04, **no data**, CS both — L315 | 0x04, no data — L78 | 0x04, no data — `el133.c` L100 |
| Post-PON settle | `_busy_wait(0.2)` = 200 ms — L316 | 300 ms — L78 | 300 ms (≥ arbiter; conservative) — L101 |
| DRF | 0x12, data [0x00] — L318 | 0x12, data {0x00} — L79 | 0x12, data {0x00} — L104 |
| Refresh wait | **two-phase, 65.0 s cumulative** — L319 + `_refresh_wait` L280-306 (phase 1 await LOW @10 ms L295-299; phase 2 await HIGH @100 ms L302-306) | 60 s, 2 s grace, single-phase — `epd_io.c` L47-56 | **65 s, two-phase arbiter structure** — `epd_io.c` L65-87 (**arbiter-over-base**, D-019 rule 2); status returned so a timeout is logged (`el133.c` L105-108) |
| POF | 0x02, data [0x00] — L321 (guard: never before BUSY high — L287-290) | 0x02, data {0x00} — L80 | 0x02, data {0x00} — L109 |
| Post-POF settle | `_busy_wait(0.2)` — L322 | 300 ms — L80 | 300 ms (conservative) — L112 |
| Repaint time | ≤ 65 s wait budget | "~35 s" comment — `el133.c` L97 | 65 s budget; preflight wall-clock entry still blank (`scripts/preflight/RESULT.md` L33); reference driver reports ~20 s (`reference/esp32-el133` README) |

BUSY semantics (critical): active-**LOW** during a refresh; POF sent
mid-refresh can latch the panel into a fault cleared only by full power
removal — inky `_refresh_wait` docstring L282-290; D-005 quirk list.

## 6. Accepted deviations (complete list, D-019 rule 6)

| Deviation | Where | Justification |
|---|---|---|
| SPI 4→10 MHz | fw `el133.c` L43 | arbiter-over-base (inky L227) |
| Refresh wait 60→65 s | fw `el133.c` L104-105 | arbiter-over-base (inky L280 default 65.0) |
| BUSY-wait structure: 2-s-grace/single-phase → two-phase wait-for-assert-then-clear | fw `epd_io.c` L65-87 | arbiter structure (inky L280-306); strictly stricter, closes the mid-refresh POF hazard window |
| `epd_wait_ready` returns 0/1 (base: void + printf) | fw `epd_io.c` L65 | lets the caller log faults (serial console); no behavioural effect on happy path |
| Post-PON / post-POF settle 200→300 ms (base value kept) | fw `el133.c` L101, L112 | longer than arbiter = conservative; base already chose 300 |
| Transport: pico-sdk SPI/GPIO → Arduino `SPI` + classic GPIO | fw `epd_io.c` | the permitted substrate swap (D-019 rule 6); sequencing unchanged |
| Pin numbers: Pico GP → XIAO GPIO | fw `epd_io.h` | permitted substrate adaptation; panel-side contract unchanged (§1.1) |
| `printf` → `Serial` | throughout | substrate |
| Added `el133_show_halves()` | fw `el133.c` L165 | station-packer contract path (architecture.md); streams exactly what `_update` (L312-313) streams |

## 7. Open facts (probes, not claims — D-022)

- **OF-1** — Byte-exact SPI-stream parity fw-vs-inky not yet demonstrated.
  Method: mock-SPI capture of inky `_update` on the Pi vs the same stream
  from fw (or golden files generated from inky); run in the XIAO week. Until
  then §4's consistency argument stands on the pre-flight photo only.
- **OF-2** — Closed 2026-12-23: the map frozen 2026-11-03 was wrong and is
  replaced (D-029). Verified on hardware 2026-12-23: stripes
  cover the whole panel (BUSY released after 29.2 s) and all four buttons report
  on their assigned pads.
- **OF-3** — Stripes pattern omits the baseline's band numerals
  (bitmap font out of scope for bring-up); parity target is band geometry +
  colours (see `components/microframe/test_patterns.h` provenance note).
- **OF-4** — inky never sets SPI mode explicitly (spidev default mode 0);
  base sets mode 0 explicitly. Treated as equivalent; a mock-capture test
  would make this moot.
- **OF-5** — PIM774 board EEPROM reported variant 27 with an unexplained
  "AC" suffix (`reference/inky/inky/eeprom.py`); pre-flight proceeded with
  manual init fallback (recorded in `scripts/preflight/RESULT.md`).
