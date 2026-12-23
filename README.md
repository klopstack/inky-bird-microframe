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
- **Detection station (component, used as-is)**: an always-on, mains-powered
  **Pi 4B** (outdoor, weatherproof enclosure) with a USB microphone running
  **BirdNET-Go** (standalone binary + web UI) — detection, retention,
  audio. Installed per its own docs; **not owned by this repository**
  (D-021).
- **Controller (owned)**: `station/controller/` — a pinned vendored copy of
  [inky-bird-frame](https://github.com/veteranbv/inky-bird-frame) (MIT) with
  two standing patches: ② a swappable AI backend for plate generation
  (Codex → Anthropic → local later) and ③ the **display node folded in** —
  most of upstream's display-node logic runs inside the controller, with the
  render step replaced by packing the selected image into a 960,000-byte panel
  buffer and serving it at `/v1/micro/*` (D-018). Bird detections flow through
  IBF's **own BirdNET-Go provider** — no bespoke coupling (D-021).
- **Microframe (owned)**: `fw/` — the display-side firmware. A faithful 1:1
  port of the inky-python EL133UF1 driver; it **drives the display and reads
  what the controller provides** (D-018).
- **Enclosures**: two 3D-printed pieces — the frame back (panel + battery
  bank + MCU + buttons) and the Pi weatherbox. Geometric seeds from
  AvianVisitors' `frame/hardware` CAD (D-017).

## What this repository owns

`fw/` (microframe firmware) · `station/` (controller vendor + patches,
deploy glue) · `enclosures/` · `docs/` · `BOM.md`.

It does **not** own: BirdNET-Go (detection component), the PIM774
board, or the Pi 4B itself.

Licensing: `fw/` is **AGPL-3.0-or-later** (vendor+adapt of dmellok's
el133-pico-driver, D-019, with NOTICE); the vendored controller upstream
portion is MIT; our additions keep their own headers.

## Guiding principle: port, don't invent

Every panel-touching behaviour in the firmware is a **line-for-line
translation** of Pimoroni's canonical driver
`reference/inky/inky/inky_el133uf1.py` (MIT), with traceability comments. The
server side adopts inky-bird-frame's controller and folds in its display node
almost verbatim; our additions are the AI-backend seam and the folded-in
render/pack/serve path — detection flows through IBF's own BirdNET-Go
provider (D-021). We do not invent new e-paper logic or new station logic
anywhere. See `docs/DECISIONS.md`.

## Repository layout

| Path         | What it is                                                                      |
| ------------ | --------------------------------------------------------------------------------- |
| `components/` | The frame's ESPHome component (`microframe`). |
| `fw/`        | Microframe firmware (ESPHome component): drives the panel, reads the controller. Started M1. |
| `station/`   | Owned server side: `controller/` (vendored IBF + pinned patches ②③ — ① withdrawn, D-021 — incl. the folded-in display node + packer) and `deploy/`. BirdNET-Go = external component, absent by design. |
| `enclosures/` | Print models (OpenSCAD) for frame back + Pi weatherbox. Started in M6.        |
| `docs/`      | Decisions, architecture, power budget, milestones.                              |
| `BOM.md`     | Bill of materials.                                                               |
| `reference/` | Untracked working clones: `inky`, `inky-bird-frame`, `el133-pico-driver`, `esp32-el133`, `avianvisitors` (enclosure-CAD reference only, D-021). Refresh with `scripts/update-reference.sh`. |

## Status

Milestone tracking in [`docs/milestones.md`](docs/milestones.md).
