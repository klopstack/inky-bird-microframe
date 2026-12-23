# Milestones

Each milestone has a hard exit criterion. No milestone blends "build" and
"characterise" — characterisation gates the next sizing/geometry decision.

## M0 — Decisions & scaffold ✅ (2026-10-04)
- [x] Decision log written (`DECISIONS.md`)
- [x] Repo scaffold, reference clones pinned by `scripts/update-reference.sh`
- [x] Architecture + protocol defined (`architecture.md`), component/owned
      boundary settled (D-014/D-015)
- [x] PIM774 power inputs: design closed 5 V-primary (D-020 — onboard
      buck serves the panel load; 3 V3 is host-assist); M1 verifies, it
      no longer adjudicates
- [x] Hardware: PIM774, LiPo cells, Pi 4B + USB mic **on hand**; XIAO S3
      in transit (ETA 2026-10-05)
- [x] Content mode resolved: **IBF plates only** (D-016)

## M1 — Panel bring-up on the bench (the port)

> **Do not do the 5 V-only runs listed below.** Superseded by the D-020
> reversal: feed PIM774 from 3V3 only and leave pins 2/4 unconnected.

Adapt dmellok's Pico C driver to the XIAO S3 per D-019 (base text +
inky-python arbiter); PlatformIO project. Deliverables: PIO project, ported
`el133.c`/`epd_io.c` with dual-citation comments, 5 V power chain for PIM774,
fixed pin map, test-pattern program.

> Since D-031 the firmware is an ESPHome component; see `fw/README.md`.

**Firmware is buildable without the XIAO — `pio run -e xiao` succeeds
(headless, 2026-10-04): 295 KiB image in the 4 MiB slot. First flash +
render happens on the bench when the XIAO lands.**

**Pre-flight (doable now, XIAO not required) — bundle: `scripts/preflight/`
(`install.sh` → venv → `preflight.py detect|test|power`, record in
`RESULT.md`):**
- [x] Copy `scripts/preflight/` to `birdie.local`; `./install.sh`,
      reboot; venv. `preflight.py detect` → DETECT_OK (2026-10-04):
      auto-detects via EEPROM **variant 27 "(EL133UF1) AC"** (handled
      identically to 21 — auto.py L44-45; the "AC" suffix is not
      documented in our sources), spidev0.0 present, straps claimed by
      the driver's own constructor check.
- [x] `preflight.py test` → the 6-colour striped pattern full-refreshed
      (bands 0-1-2-3-5-6 in logical order; **baseline photo filed 2026-10-04**
      — parity reference for the port).
- [ ] `preflight.py power` PHASE-marked run + current readings —
      **deferred**: no meter on the bench today; lands with the M1
      XIAO-week 5 V-chain measurement (D-020 procedure).
- [ ] D-020 measurements: 40-pin continuity map; board idle current;
      if a 2-channel bench supply is available, run the 5 V-only session
      (idle + one full refresh) now and, for the record, a 3 V3-only run
      (5 V pin unconnected — never concurrent) — record in
      `power-budget.md` (this pair needs no XIAO either way).

Exit criteria:
- [x] Concordance table `docs/hardware/el133-concordance.md` (dmellok ↔
      inky-python ↔ fw, every constant/timing) landed (2026-10-04); the 21
      init commands are mechanically verified by
      `scripts/conformance/check_init_conform.py` (PASS); `fw/` carries the
      AGPL text + `NOTICE.md` (D-019 vendor+adapt)
- [ ] Power chain verified (D-020; design already closed on Train A):
      40-pin continuity map confirms the buck placement; current-limited
      5 V-only run — idle + refresh currents logged in
      `power-budget.md` (expect < 0.5 W refresh); 3 V3-only run recorded
      for the file
- [ ] Test pattern renders on PIM774 driven by the XIAO S3; visual parity with
      the same pattern run via `inky` on a Pi + same panel
- [ ] 0.3 s command pacing present (code-review checklist), active-low busy
      handling present, `POF`-mid-refresh guard present
- [ ] Measured: true refresh time, peak/sustain current on the 5 V rail,
      SPI transfer time — numbers recorded in `power-budget.md`
- [ ] 10 consecutive power-on→render cycles without panel fault

## M2 — Sleep, buttons, settings
- [ ] Deep sleep ≤ 40 µA board-level (else: top-3 leak culprits chased first)
- [ ] ULP wake on wall-clock interval (default 60 min, NTP re-anchored);
      drift < 1 min/day without NTP acceptable
- [ ] GPIO button wake: prev / next walk the ring with **zero** network;
      centre long-press → menu (interval, quiet hours, test pattern, reset),
      NVS-persisted
- [ ] 50 consecutive scheduled cycles fault-free; watchdog + brown-out guards
      verified (brown-out must not be allowed to strand a panel mid-refresh —
      panel is unpowered-safe, verify no corruption on restart)

## M3 — microframe pipeline (controller ⇄ fw)
- [ ] `micro_pack.py` (owned code in the vendored controller tree) produces
      frames **byte-identical** to `inky`-on-Pi for golden test images (CI
      test in a venv)
- [ ] Controller serves `/v1/micro/manifest`, `/v1/micro/frame/{seq}`,
      `/v1/micro/event`; `display-fetch`/`display-success` heartbeats recorded
      with upstream-parity semantics
- [ ] Request-driven display cycle: selection + `DisplayState` under the
      controller `state_dir/micro/`, cycle lock, failed cycles leave the prior
      selection intact (upstream semantics)
- [ ] Microframe fw: download → SHA-256 verify → ring store → render; failure
      paths exercised (bad hash, truncated transfer, Pi down)
- [ ] End-to-end: any chosen PNG on the Pi appears on the panel within one
      cycle

## M4 — Station live: component + owned controller
- [ ] BirdNET-Go — **already installed** (owner, 2026-10-04); no flow step
      provisions it (piecewise install, D-021). Version + endpoint pinned
      in `station/STATION.md` (v20260823 @ birdie.local:80, provider
      contract verified against the live API, 2026-10-04); remaining:
      confirm species/locale filter + confidence threshold in the
      instance's settings
- [ ] IBF vendored into `station/controller/` with PROVENANCE pin; patch ③
      reuse/stub/replace matrix reviewed; patch ② AI backend seam lands
      (patch ① withdrawn, D-021 — BirdNET-Go is consumed through IBF's own
      `birdnet-go` provider, configured via `birdnet_go_url` and exercised
      against the live service); installed **piecewise**: place
      `deploy/config.toml`, run upstream's unmodified
      `install-controller-systemd.sh` against the vendored tree; all
      display-node install steps skipped (folded in, patch ③)
- [ ] Backend seam: `codex` (bit-for-bit upstream path) + `claude` smoke test
      end-to-end (profile → candidate → review loop)
- [ ] Acoustic end-to-end (plates only, D-016): chirp outside → BirdNET-Go
      detection → IBF pickup → plate selected → on the panel within 2 cycles
      when an approved plate exists; a novel species queues through
      generation + review and appears in the first approved catalog cycle
      thereafter
- [ ] Staleness parity: unplugging the frame raises the upstream
      display-staleness notification within the configured window
- [ ] Deferred: faster-than-poll display reactions (v1 truth is the frame's
      poll interval; the upstream detection channel is unaffected)

## M5 — Power audit & battery freeze
- [ ] Measured cycle/sleep numbers replace estimates; `power-budget.md` final
- [ ] Bank frozen (cell count, size, holder, disconnect) for the target
      (≥ 3 months strict-hourly; documented gating scenario ≥ 6 months)
- [ ] 72 h soak of the assembled frame: predicted vs actual; per-event
      counters validated

## M6 — Enclosures & installation
- [ ] Frame back (OpenSCAD, seeded per D-017): panel retention, LiPo bay +
      disconnect, XIAO + button bar, service hatch; printed, fitted, zero
      rattle, glass front clear
- [ ] Pi weatherbox: sealed, mic ported (compatible with the component's mic
      geometry), antenna-clear, mounted; survives a wet week outdoors;
      detection sensitivity verified vs open-air baseline
- [ ] Install docs (assembly, battery swap, re-flash, recovery) complete
