# inky-bird-microframe

A battery-powered, wireless bird frame.

- **Display**: [Pimoroni Inky Impression 13.3"](/docs/DECISIONS.md) (PIM774,
  EL133UF1, E Ink Spectra 6, 1600×1200, 6 colours) driven directly by an
  **Seeed XIAO ESP32-S3** from a **LiPo battery bank** — no always-on Pi behind
  the glass. Wakes ~hourly, checks for new content, full-refreshes only when
  the image changes, deep-sleeps. Target: **multi-month** battery life.
- **Buttons**: three on the frame's bottom edge — **prev / next** (walk the
  locally cached image ring) and **long-press → menu** (set update interval,
  NVS-persisted).
- **Detection station (component, used mostly as-is)**: an always-on,
  mains-powered **Pi 4B** (outdoor, weatherproof enclosure) with a USB
  microphone running **AvianVisitors** (BirdNET-Pi + Ted Warner's overlay).
  Detection, retention, and the live collage are that component's job. It is
  installed per its own README and is **not owned by this repository**
  (D-014).
- **Frame-driving controller (owned)**: `station/` — a pinned vendored copy of
  [inky-bird-frame](https://github.com/veteranbv/inky-bird-frame) (MIT) plus
  two standing patches (a read-only BirdNET-Pi observer provider, and a
  swappable AI backend for plate generation: Codex → Anthropic → local
  later), plus the **microframe bridge** that packs selected images into
  960,000-byte panel buffers and serves them to the frame over LAN.
- **Enclosures**: two 3D-printed pieces — the frame back (panel + battery bank
  + MCU + buttons) and the Pi weatherbox. Geometric seeds come from
  AvianVisitors' `frame/hardware` CAD (D-017).

## What this repository owns

`fw/` (the firmware — a faithful port of the inky-python EL133UF1 driver) ·
`station/` (controller vendor + patches, microframe bridge + packer, deploy
glue) · `enclosures/` · `docs/` · `BOM.md`.

It does **not** own: BirdNET-Pi / AvianVisitors (component), the PIM774 board,
or the Pi 4B itself.

## Guiding principle: port, don't invent

Every panel-touching behaviour in the firmware is a **line-for-line
translation** of Pimoroni's canonical driver
`reference/inky/inky/inky_el133uf1.py` (MIT), with traceability comments. The
server side adopts inky-bird-frame's controller and reuses its rotation/
trust/telemetry code; our additions are the observer provider, the AI-backend
seam, and the pack-and-serve bridge. We do not invent new e-paper logic or
new station logic anywhere. See `docs/DECISIONS.md`.

## Repository layout

| Path         | What it is                                                                      |
| ------------ | ------------------------------------------------------------------------------- |
| `fw/`        | ESP32-S3 firmware (PlatformIO). Started in M1.                                  |
| `station/`   | Owned server software: `controller/` (vendored IBF + pinned patches), `microframe/` (bridge + inky-algorithm packer + golden tests), `deploy/` (units + wiring config). BirdNET-Pi/AvianVisitors = external component, absent by design. |
| `enclosures/` | Print models (OpenSCAD) for frame back + Pi weatherbox. Started in M6.        |
| `docs/`      | Decisions, architecture, power budget, milestones.                              |
| `BOM.md`     | Bill of materials.                                                               |
| `reference/` | Untracked working clones: `inky`, `inky-bird-frame`, `el133-pico-driver`, `esp32-el133`, `avianvisitors`. Refresh with `scripts/update-reference.sh`. |

## Status

Milestone tracking in [`docs/milestones.md`](docs/milestones.md).
