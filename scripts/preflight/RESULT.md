# Pre-flight result — Pi bring-up, PIM774 (M1 slice, XIAO-free)

Fill in after the run; this feeds `docs/power-budget.md` (D-020
verification log) and the port parity baseline.

- Date / operator: 2026-10-04 / benklop
- Pi: `birdie.local` — kernel `uname -r`: ________ (fill in)
- config.txt deltas applied: _________ (backup at `*.preflight-backup`)
- inky version: `pip show inky` = ________ ; pillow = ________; numpy = ________

## Detection

- `detect` output (paste MODEL/RES/SPIDEV lines below):
  ```
  ```
- Detected panel: EL133UF1 expected, 1600×1200 (orientation either)

## Visual baseline

- Photo(s) of the striped test pattern (names; all 6 colour bands,
  numerals legible): `baseline-stripes-2026-10-04.jpg` (this directory,
  filed 2026-10-04 — the parity reference for the M1 firmware port)
- Band ordering sanity: 0 1 2 3 5 6 left→right (logical coords)
- Defects observed (ghosting, uneven margins, dead bands): ______________

## Timing / power (phase-marked `power` run)

**Status (2026-10-04): no meter available on the bench — this section is DEFERRED to the M1 XIAO-week measurement, where the panel hangs off its own 5 V chain and reads cleanly (D-020 procedure, no Pi-rail bleed). The `test` run's wall-clock refresh time is recorded below when run.**

- Idle current @5 V (PHASE IDLE): _______ mA ⇒ _______ W
- Refresh peak (PHASE REFRESH START→END): _______ mA
- Refresh average over full refresh: _______ mA ⇒ _______ W
  (budget: < 0.5 W per Waveshare-sibling data point; log actual)
- Refresh wall-clock: _______ s (driver busy-wait ceiling ~65 s)
- Capture method: bench supply / inline meter / PSU readout — ________

## Verdicts

- [x] Panel detects and full-refreshes via stock inky-python (2026-10-04,
      birdie.local; variant 27 via EEPROM auto-detect)
- [x] Baseline photo filed (parity reference for the M1 firmware port):
      `baseline-stripes-2026-10-04.jpg`
- [ ] Idle + refresh currents logged in `docs/power-budget.md`
- [ ] (Later, when done validating) `remove.sh` run; SPI confirmed
      absent after reboot

Notes: _______________________________________________________________
