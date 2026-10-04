# STATION.md — operational state of `birdie.local`

Living notes on the *external, unmodified* side of the station (D-015
boundary: this file records what the component is, it configures
nothing). Updated at M4 install and whenever the component changes.

## Detection component — BirdNET-Go

- Instance: **`birdie.local:80`** (plain HTTP, trusted LAN — never
  internet-exposed, per upstream network requirements)
- `birdnet_go_url` value for the controller's `config.toml`:
  `http://birdie.local`
- **Version `20260823`** (build 2026-08-23T19:06:15Z) — dated release
  scheme; re-pin if the instance upgrades
- Verified 2026-10-04:
  - UI at `/ui/dashboard` (root 302 → it)
  - `/health` + `/api/v2/health` → `healthy`, database connected
  - Host: Pi 4B (4 GB RAM, ~105 GB free at check time)
- **IBF provider contract verified against the live instance**
  (2026-10-04): the exact call upstream makes —
  `GET /api/v2/analytics/species/summary?limit=N&start_date=YYYY-MM-DD&end_date=YYYY-MM-DD`
  — returned 200 with the shape `birds.fetch_birdnet_go_species` parses
  (rows with `common_name`, `scientific_name`, `count`, `last_heard`):

  ```json
  [{"scientific_name":"Dryobates pubescens","common_name":"Downy Woodpecker",
    "species_code":"dowwoo","count":1,
    "first_heard":"2026-10-04T16:41:04-04:00",
    "last_heard":"2026-10-04T16:41:04-04:00","avg_confidence":0.77,...}]
  ```

- Mic audible, detections flowing (first of the day: Downy Woodpecker
  16:41 EDT, conf 0.77).
- Outstanding (M4): species/locale filter choice + minimum-confidence
  threshold confirmed in the instance's own settings.

## Frame panel (experimental strap)

- PIM774 attached to the 40-pin header **for the M1 pre-flight only**
  (XIAO-free slice). Bring-up results land in
  `scripts/preflight/RESULT.md`; currents feed `docs/power-budget.md`.
- **Bring-up COMPLETE (2026-10-04):** `detect` → DETECT_OK; EEPROM
  auto-detect works (board identity: **variant 27, "Spectra 6 13.3
  1600 x 1200 (EL133UF1) AC"** — the "AC" suffix is undocumented in our
  sources; auto.py L44-45 treats 21/27 identically). `test` → full
  6-band refresh, baseline photo filed (parity reference for the M1
  port). Current readings: **deferred** — no meter on the bench; they
  land with the XIAO-week 5 V-chain measurement (D-020).
- From the XIAO day onward the panel leaves the Pi and rides its own
  5 V power chain (D-020 closed: 5 V input, onboard buck).
