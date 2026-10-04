# station/ — the owned server-side brain

Scope rule (D-014/D-015): **this directory contains only what the repository
owns.** The detection station is an external component and deliberately
appears nowhere here except as configuration.

## Division of labour

| Piece                        | Owner            | Notes                                                       |
| ---------------------------- | ---------------- | ----------------------------------------------------------- |
| BirdNET-Pi + AvianVisitors overlay (detection, retention, collage, illustrations, admin UI) | **Component — as-is** | Installed on the Pi 4B per *its* README (`newinstaller.sh`); this repo never vendors, forks or patches it. CC BY-NC-SA ⇒ personal/non-commercial. |
| `controller/`                | **this repo**    | Vendored inky-bird-frame (MIT), commit-pinned via `PROVENANCE.md`, standing patches listed below. |
| `microframe/`                | **this repo**    | Bridge service: runs the upstream display cycle, packs images, serves `/micro/*`. |
| `deploy/`                    | **this repo**    | systemd units for the owned services + `station.toml` (component pointers, ports, backend choice). |

Boundary rule: everything here must remain meaningful and runnable while the
component is entirely unmodified.

## `controller/` — vendored inky-bird-frame

Vendor by copy (not submodule): `PROVENANCE.md` records upstream URL + commit
SHA + date + the diffstat of our patches. Re-sync = re-copy, `diff -ruN`
review, PROVENANCE bump.

Standing patches (each justified in PROVENANCE.md; keep the set minimal):

1. **`birdnet-pi` provider** — read-only observer of the component's local
   detections SQLite database (path taken from `station.toml`; schema details
   pinned at M4 against the installed BirdNET-Pi). Emits the same normalised
   observation records the other providers produce, feeding the existing
   species-resolution and priority-display-turn paths. Passive: no writes to
   component state, no new protocol. Mirrors the offline stance of upstream's
   own `birdnet-analyzer` provider.
2. **AI backend seam** — `backend = "codex" | "claude" | (later) "local"`.
   Today's Codex-CLI-subprocess behaviour (sandboxed tmp dirs, prompts from
   `prompts.py`, JSON-schema outputs, file artifacts) becomes the `codex`
   implementation — semantics unchanged — wrapped in a `GenerationBackend`
   ABC; `ClaudeBackend` matches the same interface (Claude Code CLI subprocess
   or Messages API + structured output, decided at M4). Everything downstream
   of the backend (validation, review loop, checksums, catalog writes) is
   untouched.

## `microframe/` — the bridge (the display node, reborn)

Owns the ESP-facing surface (`/micro/manifest`, `/micro/frame/{seq}`,
`/micro/event` — see `../docs/architecture.md`):

- Executes the **upstream display cycle** per poll (selection via
  `selection.py`, shuffle bag, `DisplayState`, telemetry POST to the
  controller) so rotation behaviour stays byte-for-byte upstream (D-004).
- Packs the selected display image with the **inky algorithm** (D-008):
  `set_image` semantics (6-colour P-mode → no dither; other modes → satur-
  ation-blended palette at 0.5 + Pillow Floyd–Steinberg) → remap
  `[0,1,2,3,5,6]` → `show()` transform (rot90(-1), split @600, 4-bit pack,
  hi nibble = even) → exactly 960,000 bytes.
- **Golden tests** (`test_golden/`): fixture PNGs + expected binaries, where
  the expected side is produced by real `inky` in a venv on a Pi with a
  mock/no-op SPI — same input must yield byte-identical frames in CI.

## `deploy/`

- `controller.service`, `microframe.service` (Restart=always, After=network).
- `station.toml`: component pointers (BirdNET-Pi DB path, AV collage URL),
  IBF controller config (discovery: `birdnet-pi` + enabled extras),
  `backend` selection, bridge bind address/port, frame node allowlist.
