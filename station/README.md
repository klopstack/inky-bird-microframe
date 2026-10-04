# station/ — the owned controller

Scope rule (D-014/D-015/D-018): this directory contains only what the
repository owns. The detection station is an external component and appears
here only as configuration. The former standalone "microframe bridge" service
is dissolved (D-018): its substance lives inside the vendored controller as
patch ③.

```
station/
  controller/        # vendored inky-bird-frame (MIT), commit-pinned
    PROVENANCE.md    # upstream URL + SHA + date + diffstat + patch justifications
    <upstream tree/> # unmodified except where a patch says so
    (patches 1-3 — see below)
  deploy/
    controller.service   # systemd unit (NoNewPrivileges, PrivateTmp, as upstream)
    station.toml         # component pointers + owned-service config
```

Vendor by copy (not submodule): re-sync = re-copy, `diff -ruN` review,
PROVENANCE bump.

## Standing patches (each justified in PROVENANCE.md; keep the set minimal)

### 1. `birdnet-pi` provider
Read-only observer of the component's local detections SQLite database (path
from `station.toml`; schema pinned at M4 against the installed BirdNET-Pi).
Emits the same normalised observation records the other providers produce,
feeding the existing species-resolution and priority-display-turn paths.
Passive: no writes to component state, no new protocol. Mirrors the offline
stance of upstream's own `birdnet-analyzer` provider.

### 2. AI backend seam
`backend = "codex" | "claude" | (later) "local"`. Today's Codex-CLI-subprocess
behaviour (sandboxed tmp dirs, prompts from `prompts.py`, JSON-schema outputs,
file artifacts) becomes the `codex` implementation — semantics unchanged —
wrapped in a `GenerationBackend` ABC; `ClaudeBackend` matches the same
interface (Claude Code CLI subprocess or Messages API + structured output,
decided at M4). Everything downstream of the backend (validation, review
loop, checksums, catalog writes) is untouched.

### 3. Microframe display node (folded-in display node, D-018)
Upstream's display node has seven cycle steps; six and a half survive in the
controller:

| Upstream piece | Disposition |
| --- | --- |
| catalog fetch/parse, selection policies, `_latest_unseen_detection`, `DisplayState` read/validate/write, cycle lock, atomic state writes | reused as-is (imported) |
| `detect_inky_display()` | stubbed (no panel on the controller Pi; fixed 1600x1200) |
| `show_on_inky()` render | replaced: pack the species `display.png` with the inky algorithm, store the 960,000-B buffer content-addressed, advertise in the manifest |
| `_report_display_event` (cross-process POST) | collapsed in-process: same `display-last-fetch.json` / `display-last-success.json` heartbeat records, so notification staleness semantics are unchanged |

New owned code for this patch:
- `micro_node.py` — request-driven cycle runner for the frame node
  (`DisplayState` under the controller `state_dir/micro/`);
- `micro_pack.py` — the packer; **golden tests** (`test_golden/`): fixture
  PNGs + expected 960,000-B binaries produced by real `inky` in a venv;
  same input must be byte-identical in CI;
- routes on the existing controller server:
  `GET /v1/micro/manifest` · `GET /v1/micro/frame/{seq}` ·
  `POST /v1/micro/event` (spec in `../docs/architecture.md`).

Cycle trigger: the frame's manifest poll. The frame's menu (interval, quiet
hours, refresh-now) is the sole cadence authority; the controller's own
schedulers (observation refresh, generation) run independently, as upstream.

## `deploy/`
- `controller.service` (Restart=always, After=network, sandboxed).
- `station.toml`: component pointers (BirdNET-Pi DB path, AV hostname),
  discovery config (`birdnet-pi` + enabled extras), `backend` selection,
  bind address/port, frame `node_id` allowlist, quiet-hours passthrough.

## Licensing boundary
Upstream is MIT and stays attributed in `controller/`. The component
(BirdNET-Pi/AvianVisitors) is CC BY-NC-SA and lives nowhere in this tree.
Our patch files are new files or small clearly-marked hunks — the boundary
must remain auditable from `PROVENANCE.md` alone.
