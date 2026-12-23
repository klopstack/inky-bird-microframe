# Architecture

> **As built (D-030 and D-031, 2026-12-23)** where this differs from the text below: there
> is no `/v1/micro/event`; the manifest's `last` and `drawn` parameters acknowledge the
> plate. The ring is four raw flash slots, not LittleFS. Buttons are
> newer/older/newest/poll now; there is no on-panel menu, quiet hours or NTP. The
> firmware is an ESPHome component; settings and updates come from ESPHome, and the
> flash holds two app slots.

```
 ┌─ OUTDOOR, mains power ────────────────────────────────────────────┐
 │  Pi 4B (hostname birdnet)                                         │
 │                                                                   │
 │  [component, as-is] BirdNET-Go                                    │
 │   binary + web UI · USB mic → detections, audio,                  │
 │   retention, detection policy                                      │
 │                     │ read-only HTTP (species summary)             │
 │                     ▼                                              │
 │  [owned] Controller = vendored inky-bird-frame (MIT, pinned)      │
 │   core: discovery · generation · review · catalog · scheduler     │
 │   ① upstream’s BN-Go provider      ② AI backend: codex|claude|local │
 │   ③ microframe display node (upstream cycle, folded in):          │
 │      selection + shuffle bag + DisplayState (controller state)    │
 │      pack display.png → 960,000 B (inky algorithm, cached)        │
 │      /v1/micro/manifest · /v1/micro/frame/{seq} · /v1/micro/event │
 └──────────────────────────────┬────────────────────────────────────┘
                                │ trusted-LAN HTTP
 ┌──────────────────────────────▼────────────────────────────────────┐
 │  INDOOR, battery — microframe (owned, fw/)                        │
 │  XIAO ESP32-S3 — drives the display, reads what the controller    │
 │  provides                                                         │
 │  DEEP_SLEEP ⇄ ULP wake (interval) / GPIO wake (buttons)           │
 │  poll → (download if new) → full refresh → sleep                  │
 │  3 buttons (prev/next = local ring, menu) · LittleFS 4-frame ring │
 │  SPI 4-wire 10 MHz → PIM774 Inky Impression 13.3"                 │
 │  (EL133UF1, Spectra 6, 1600×1200) · LiPo bank                     │
 └────────────────────────────────────────────────────────────────────┘
```

Plain HTTP on a trusted private LAN (parity with upstream, which ships no
auth/TLS); integrity via SHA-256 everywhere (parity with upstream display
node).

## Terms (D-018)

- **Controller** (owned) — the vendored inky-bird-frame service with its three
  standing patches, including ③ the **folded-in display node**: upstream's
  cycle logic (catalog parse, selection, shuffle bag, `DisplayState`, cycle
  lock, detection priority) running server-side, with the render step
  replaced by pack-and-register.
- **Microframe** (owned, `fw/`) — the display side: drives the panel (1:1
  port of the inky-python EL133UF1 driver) and reads what the controller
  provides. No selection logic, no catalog state — a disciplined client.
- **Component** (unowned) — BirdNET-Go, untouched.

## Components vs. owned

| Layer                    | What                                            | Ownership                                          |
| ------------------------ | ----------------------------------------------- | -------------------------------------------------- |
| Detection + station UI   | BirdNET-Go (binary + web UI)                       | **Component — as-is** per its own docs; never modified by this repo |
| Controller + display node| inky-bird-frame (MIT), vendored + pinned           | **Ours** — patches ②③ (① withdrawn, D-021) in `PROVENANCE.md`     |
| Microframe               | XIAO ESP32-S3 firmware (1:1 port of inky-python EL133UF1 driver) | **Ours**            |

The only contact the owned side makes with the component is a **read-only**
species-summary HTTP request to the BirdNET-Go API — and it is *upstream's*
request, issued by IBF's own BirdNET-Go provider. No writes, no bespoke
protocol, no component modification; the component keeps running stock.

## Folding mechanics (patch ③, reuse / stub / replace)

| Upstream display-node piece | Disposition                                        |
| --------------------------- | -------------------------------------------------- |
| `parse_catalog_entries`, selection (`sequential`/`shuffle`/`shuffle_bag`/weighted), `_latest_unseen_detection`, `DisplayState` read/validate/write, `exclusive_display_cycle_lock`, atomic state writes | **Reused as-is** — imported, not copied |
| `detect_inky_display()` (EEPROM probe of a local panel) | **Stubbed** — controller Pi has no panel; geometry is fixed 1600×1200 |
| `show_on_inky()` render step | **Replaced** — pack the species `display.png` with the inky algorithm (D-008), store the 960,000-B buffer content-addressed, advertise in the manifest |
| `_report_display_event` (POST to separate controller) | **Collapsed in-process** — same heartbeat records (`display-last-fetch.json` / `display-last-success.json`), so notification staleness semantics are unchanged |

Accepted deviation: upstream keeps display addressing out of controller state;
we move it in (justification in D-018). Everything else — trust model,
integrity, one-controller/one-display topology, "outage never blanks the
panel" — is preserved. The latter rests on the panel's zero-power image hold
plus the microframe's local ring, not on the controller.

## Cadence: request-driven cycles

The controller runs a display cycle **when the microframe polls**
(`/v1/micro/manifest`). The frame's menu is therefore the sole cadence
authority (interval 15–240 min, quiet hours, refresh-now), and a dead/offline
frame simply stops requesting cycles. The controller's own schedulers
(observation refresh, generation) run independently, exactly as upstream.

## What the panel shows (D-016, resolved)

**IBF field-journal plates only.** The microframe renders approved catalog
plates (and its built-in diagnostic test patterns) — nothing else. The
(pre-AV) illustration bundles are out of scope for this project (other
displays/capacities later); no code in this repo consumes them.

Critical path for a **new** species: detection → generation (chosen AI
backend) → independent review → approval → catalog → display. Until its plate
is approved, the species is simply not on the panel yet. Already-approved
species turn immediately via the priority display turn and shuffle bag.

## Enclosure seeds (D-017; reference-only since D-021)

Geometry comes from AvianVisitors' hardware files (`frame/hardware/`:
`BirdMic.step` + `birdMicPrint.3mf`, `BirdPicBacking.step`, `MicMount.3mf`)
— CAD-as-reference now that the AV software is retired. Still the starting
points for the weatherbox mic port and the frame-back mating faces
(adapt + credit).

## The microframe's state machine

```
            ┌─────────────┐  ULP wake (interval) / GPIO wake (button)
            │ DEEP_SLEEP  │◄───────────────────────────────────────────┐
            └──────┬──────┘                                            │
                   ▼                                                   │
             BOOT+CONFIG ──button?──► LOCAL_NAV (prev/next in ring)    │
                   │                        │ render → sleep           │
                   ▼                        ▼                          │
              WIFI_CONNECT ──fail×3─────────── sleep w/ backoff flag   │
                   ▼                                                   │
      GET /v1/micro/manifest (node_id, last_sha)                       │
      (controller runs this node's display cycle; fetch-heartbeat)     │
                   │ unchanged ───────────────────────────────────────►┤
                   ▼ new                                               │
  DOWNLOAD 960,000 B frame + Content-SHA256 → verify                   │
                   ▼ (mismatch → discard, retry 1, event=render_fail)  │
  STORE in LittleFS ring (≤ N frames, FIFO evict) + NVS index          │
                   ▼                                                    │
  RENDER: full refresh (faithful port, D-005)                          │
                   ▼                                                    │
  POST /v1/micro/event {render_ok} (→ display-success heartbeat) ─────►┘
```

- **LOCAL_NAV** needs no network: prev/next walk the ring; only a long-press
  "refresh now" (or the scheduled cycle) touches the network.
- **Manifest "unchanged"** is a tiny 200 body (`{"unchanged": true}`).
- **Radio discipline**: modem sleeps before DTM/refresh begins — the
  refresh runs on SPI + flash alone; on Train A the shared rail is the
  5 V bus (the XIAO rides 5 VIN), and a refresh dip there would brown-out
  the modem mid-write (see `power-budget.md § Power trains`).
- Panel power is never cut by software; the e-paper holds the image at 0 W, so
  "sleep" is purely ESP32-side. (Hardware master disconnect exists for
  battery maintenance.)

## microframe HTTP surface (controller routes, patch ③)

Same trust model as upstream; the frame is the only expected client.

| Endpoint            | Method | Body                                                        |
| ------------------- | ------ | ----------------------------------------------------------- |
| `/v1/micro/manifest` | GET   | `?node=<id>&last=<sha256>` → runs the node's display cycle, records `display-fetch` → `{"schema":1, "tz":"...", "unchanged":false, "current":{"seq":n,"sha256":"…","bytes":960000,"kind":"plate|test","title":"Eastern Bluebird","taxon":12942}}` or `{"schema":1,"unchanged":true}` |
| `/v1/micro/frame/{seq}` | GET | `application/octet-stream`, exactly 960,000 bytes, header `Content-SHA256` |
| `/v1/micro/event`   | POST   | `{"node","event":"render_ok|render_fail|nav|poll_miss|menu","seq","sha256","ts_ms","batt_mv"}` — `render_ok` records `display-success` (upstream heartbeat semantics); other events extend the notification vocabulary without touching upstream routes |

Node identity: a stable `node_id` generated once on the frame and stored in
NVS. Routes keep upstream conventions (reject browser Origins, bounded
payloads, local request logging).

## Frame buffer format (shared contract, fw ↔ controller)

Defined by `inky/inky/inky_el133uf1.py` `show()` L332-354 — do not negotiate:

1. Logical image 1600×1200, colour index ∈ {0,1,2,3,5,6}.
2. Region transform: `rot90(-1)` (optional h/v flips applied first).
3. Split into left/right halves at column 600 → two 960,000-pixel buffers.
4. Pairwise 4-bit pack: byte = `(even_pixel << 4) | odd_pixel`.
5. Result: **960,000 bytes**, left half first (DTM to CS0, then CS1).

Quantisation is performed controller-side per D-008 and is invisible to this
format.

## Flash partitioning (XIAO ESP32-S3, 8 MB)

Working layout (finalised at M1): nvs 24 K · otadata 24 K · app0 4 MB (single
OTA slot; reflash is USB/serial) · **LittleFS 3.8 MB ⇒ 4-frame ring**
(4 × 960 KB + fs slack). If offline nav needs deeper history: 16 MB-flash
variant or SPI SD — deferred, not assumed.

## Settings (NVS, microframe)

`node_id`, `interval_min` (default 60; menu range 15–240), quiet hours,
`last_rendered_sha`, ring index (seq, sha, len, acquired_ts, kind/title/taxon
per slot), NTP anchor, debug flags.
