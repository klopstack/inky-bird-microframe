# Architecture

```
 ┌─ OUTDOOR, mains power ────────────────────────────────────┐   ┌─ INDOOR, battery ────────────────────────────┐
 │  Pi 4B (hostname birdnet)                                 │   │                                              │
 │                                                           │   │  XIAO ESP32-S3                                │
 │  [component, as-is] AvianVisitors                         │   │                                              │
 │   BirdNET-Pi + overlay · USB mic → detections, collage,  │   │  ┌────────┐   ┌──────────────┐               │
 │   illustrations, retention                                 │   │  │ deep    │◄──│ ULP timer   │ (hourly)     │
 │                     │ read-only local SQLite               │   │  │ sleep   │   │ GPIO wake   │ (buttons)    │
 │                     ▼                                       │   │  └────┬───┘   └──────────────┘               │
 │  [ours] inky-bird-frame controller (vendored, MIT)         │   │       │ wake                                 │
 │    ① birdnet-pi provider      ② AI: codex | claude | local │   │  ┌────▼───────────────────────────┐          │
 │                     │ approved catalog                      │   │  │ connect → poll → (dl if new)   │          │
 │                     ▼                                       │   │  │ → full refresh → sleep         │          │
 │  [ours] microframe bridge                                  ├──┼──│ └────┬───────────────────────────┘          │
 │   runs the upstream display cycle · packs 960 kB (inky algo)│   │       │ SPI 4-wire, 10 MHz                    │
 │   /micro/manifest · /micro/frame/{seq} · /micro/event       │   │       ▼                                       │
 └─────────────────────────────────────────────────────────────┘   │  PIM774 Inky Impression 13.3"                │
                                                                   │  + 3 buttons, LiPo bank                     │
                                                                   └──────────────────────────────────────────────┘
```

Plain HTTP on a trusted private LAN (parity with upstream, which ships no
auth/TLS); integrity via SHA-256 everywhere (parity with upstream display
node).

## Components vs. owned

| Layer                    | What                                            | Ownership                                          |
| ------------------------ | ----------------------------------------------- | -------------------------------------------------- |
| Detection + station UI   | AvianVisitors (BirdNET-Pi + overlay), CC BY-NC-SA | **Component — as-is** per its README; never modified by this repo |
| Plate/catalog brain      | inky-bird-frame (MIT), vendored + pinned        | **Ours** — patches ①② justified in `PROVENANCE.md` |
| Frame bridge             | microframe service + inky-algo packer           | **Ours**                                           |
| Frame                    | XIAO ESP32-S3 firmware (1:1 port of inky-python EL133UF1 driver) | **Ours**            |

The only contact the owned side makes with the component is a **read-only**
observation of BirdNET-Pi's local detections database (patch ①). No writes,
no protocol, no component modification — the component must keep running
stock while this project stands.

## What the panel shows (pending owner call, D-016)

- **Cards** (AV tradition): the component's bundled regional illustrations
  (perched + flight, per species) composed into a labelled frame image —
  instant, stylistically uniform, zero per-species AI.
- **Plates** (IBF tradition): AI-generated field-journal plates with
  independent review — richer, slower to first produce, backend-selectable
  (Codex → Anthropic → local).
- **Hybrid (interim recommendation)**: cards are the default fast path;
  plates are the featured mode (new/rare species, or on demand). M4 content
  work waits on this call.

## Enclosure seeds (D-017)

AvianVisitors ships CAD + prints for its mic (`frame/hardware/BirdMic.step`,
`birdMicPrint.3mf`) and picture backing (`BirdPicBacking.step`,
`MicMount.3mf`). They are the geometric starting points for the weatherbox
mic port and the frame-back mating faces (adapt + credit).

## The frame's state machine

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
              GET /micro/manifest (node_id, last_sha)                  │
                   │ unchanged ───────────────────────────────────────►┤
                   ▼ new                                               │
        DOWNLOAD 960,000 B frame + Content-SHA256 → verify             │
                   ▼ (mismatch → discard, retry 1, event=fail)         │
        STORE in LittleFS ring (≤ N frames, FIFO evict) + NVS index    │
                   ▼                                                    │
        RENDER: full refresh (faithful port, D-005) ──────────────────►┘
```

- **LOCAL_NAV** needs no network: prev/next walk the ring; only a long-press
  "refresh now" (or the scheduled cycle) touches the network.
- **Manifest "unchanged"** is a tiny 200 body (`{"unchanged": true}`) — no 304
  subtleties on the constrained client.
- Panel power is never cut by software; the e-paper holds the image at 0 W, so
  "sleep" is purely ESP32-side. (Hardware master disconnect exists for
  battery maintenance.)

## microframe HTTP surface (Pi 4B)

Implemented by the owned bridge service; same trust model as upstream. It
**executes the upstream display cycle** (selection + state + telemetry POSTs)
internally, then adapts the output:

| Endpoint             | Method | Body                                                        |
| -------------------- | ------ | ----------------------------------------------------------- |
| `/micro/manifest`    | GET    | `?node=<id>&last=<sha256>` → `{"schema":1, "tz":"...", "unchanged":false, "current":{"seq":n,"sha256":"…","bytes":960000,"kind":"card|plate|test","title":"Eastern Bluebird","taxon":12942}}` or `{"schema":1,"unchanged":true}` |
| `/micro/frame/{seq}` | GET    | `application/octet-stream`, exactly 960,000 bytes, header `Content-SHA256` |
| `/micro/event`       | POST   | `{"node","event":"render_ok|render_fail|nav|poll_miss|menu","seq","sha256","ts_ms","batt_mv"}` — mirrors upstream telemetry semantics |

Node identity: a stable `node_id` generated once and stored in NVS.

## Frame buffer format (shared contract, fw ↔ station)

Defined by `inky/inky/inky_el133uf1.py` `show()` L332-354 — do not negotiate:

1. Logical image 1600×1200, colour index ∈ {0,1,2,3,5,6}.
2. Region transform: `rot90(-1)` (optional h/v flips applied first).
3. Split into left/right halves at column 600 → two 960,000-pixel buffers.
4. Pairwise 4-bit pack: byte = `(even_pixel << 4) | odd_pixel`.
5. Result: **960,000 bytes**, left half first (DTM to CS0, then CS1).

Quantisation is performed on the Pi per D-008 and is invisible to this format.

## Flash partitioning (XIAO ESP32-S3, 8 MB)

Working layout (finalised at M1): nvs 24 K · otadata 24 K · app0 4 MB (single
OTA slot; reflash is USB/serial) · **LittleFS 3.8 MB ⇒ 4-frame ring**
(4 × 960 KB + fs slack). If offline nav needs deeper history: 16 MB-flash
variant or SPI SD — deferred, not assumed.

## Settings (NVS)

`node_id`, `interval_min` (default 60; menu range 15–240), quiet hours,
`last_rendered_sha`, ring index (seq, sha, len, acquired_ts, kind/title/taxon
per slot), NTP anchor, debug flags.
