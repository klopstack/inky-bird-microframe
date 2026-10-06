# INSTALL — bringing up the controller on birdie.local (piecewise)

Scope rule (D-021): **nothing here touches the detection component.**
BirdNET-Go (instance `http://birdie.local`, v20260823 — see
[`../STATION.md`](../STATION.md)) is already installed and authoritative;
this procedure installs only the IBF controller side, with upstream's own
machinery pointed at the vendored tree ([`../controller/PROVENANCE.md`](../controller/PROVENANCE.md)).

## Prerequisites (checked by the installer itself)

- Linux with systemd (Pi 4B, `birdie.local`)
- `uv` on PATH (the installer exits if it cannot find one)
- `sudo` (installs system services + timers)
- the repository clone on the station (e.g. `~/inky-bird-microframe`)

## Steps

1. **Place the configuration** (the installer refuses to run without it):

   ```sh
   install -d -m 700 ~/.config/inky-bird-frame
   cp ~/inky-bird-microframe/station/deploy/config.toml \
      ~/.config/inky-bird-frame/config.toml
   cp ~/inky-bird-microframe/station/deploy/config.env.example \
      ~/.config/inky-bird-frame/controller.env
   chmod 600 ~/.config/inky-bird-frame/controller.env
   ```

   Site-specific edits before first run: review `[discovery]`
   (the BirdNET-Go URL is already set; adding `inaturalist` as an extra
   source also requires a location key — see `config.toml` comments) and
   `[schedule]` (generation cadence).

2. **Run the upstream installer, unmodified**, from the vendored tree:

   ```sh
   cd ~/inky-bird-microframe/station/controller
   INKY_BIRD_APP_DIR="${HOME}/Services/inky-bird-frame" \
     ./deploy/install-controller-systemd.sh
   ```

   Contract (deploy/install-controller-systemd.sh): copies the tree to
   `INKY_BIRD_APP_DIR`, `uv sync`s against the locked dependency set
   (Python 3.11 by default), reads the config from
   `~/.config/inky-bird-frame/config.toml`, and emits
   `inky-bird-frame-controller.service` plus the
   `inky-bird-frame-refresh.timer` / `-generate` / `-catalog-publish` /
   `-notifications` timers (exact names grepped from the installer,
   2026-10-06). The schedulers stay upstream's, generated from the very
   tree PROVENANCE pins.

3. **Verify**:

   ```sh
   systemctl status inky-bird-frame-controller.service
   systemctl list-timers --no-pager | grep inky-bird-frame
   journalctl -u inky-bird-frame-controller -n 50 --no-pager
   ```

   Expect the observation-refresh cycle to hit
   `http://birdie.local/api/v2/analytics/species/summary` (verified
   endpoint shape, STATION.md) and the catalog to begin populating under
   the app dir's `catalog/`.

## Never run

`install-display-node.sh` / `install-display-local.sh` (and the matching
upstream `docs/installation.md` §2–3): the display node is folded into the
controller (D-018); the panel's job belongs to the microframe firmware
(`fw/`, M1–M3).

## Known limbo until patch ② lands (D-023)

The vendored tree @ `15eefcc2` generates via the Codex CLI subprocess, and
no `codex` binary exists on the station: generation cycles will log failures
until the `GenerationBackend` seam + local-stack backend land in the vendored
tree. The controller itself (discovery, catalog, display-node duties) is
functional in the meantime. Optional until then:

```sh
systemctl stop inky-bird-frame-generate.timer  # silence the failures
```

Updates: re-copy the vendored tree (re-export at the new SHA, diff review,
PROVENANCE bump) and re-run the same installer — the upstream update flow.
