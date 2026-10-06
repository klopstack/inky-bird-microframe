# PROVENANCE — vendored inky-bird-frame

Vendored by copy (not submodule), per `station/README.md`.

| Field | Value |
| --- | --- |
| Upstream | <https://github.com/veteranbv/inky-bird-frame> (MIT; see `LICENSE` in this tree) |
| Commit | `15eefcc2cdf1538a61f3653bd4cc8720641ede6b` (`Publish Gray-cheeked Thrush (#297)`) |
| Vendored | 2026-10-06 |
| Method | `git -C reference/inky-bird-frame archive 15eefcc2… \| tar -x --exclude 'catalog'` |

## Diffstat vs. upstream @ `15eefcc2`

```
intentional exclusion: catalog/ (879 files, 1.1 GB upstream demo plates)
all other files:        byte-identical (verified 2026-10-06 with
                        `diff -rq --exclude=.git --exclude=catalog`
                        between reference/inky-bird-frame and this tree)
patches applied:        none yet (standing patches ②–③ pending, see below)
```

Why `catalog/` is excluded: upstream ships a demo catalog of pre-made
plates as repository content. Nothing in `src/`, `tests/`, or
`deploy/install-controller-systemd.sh` references it (verified by grep,
2026-10-06); the controller builds its own catalog at runtime under the
configured `catalog_dir` from real station data. Keeping the 1.1 GB of
demo bitmaps out of this repository is deliberate; re-sync restores the
exclusion rule, not the files.

Re-sync procedure (owner's, per `station/README.md`): re-export at the
chosen upstream SHA, `diff -ruN` review, bump the table above.

## Standing patches (justifications; keep the set minimal)

1. **withdrawn (D-021)** — BirdNET-Go switched the detection component;
   upstream ships its own `birdnet-go` discovery provider
   (`config.py` L34 `DiscoveryProvider.BIRDNET_GO = "birdnet-go"`,
   required `birdnet_go_url` at L621-622; the live instance's
   `/api/v2/analytics/species/summary` response shape was verified against
   `birds.fetch_birdnet_go_species` on 2026-10-04, log in
   `station/STATION.md`). No observer code is added here.
2. **AI backend seam (planned, D-023)** — wraps the existing
   `CodexRunner` behaviour (sandboxed tmp dirs, `prompts.py` prompts,
   schema-constrained outputs, file artifacts) in a `GenerationBackend`
   interface at its sole construction site (`controller.py` L1842-1850);
   adds a `local` backend speaking to the owner's local LLM stack
   (llama-swap, OpenAI-compatible, `http://192.168.3.96:8080/v1` — see
   `docs/DECISIONS.md` D-023 for measured capability mapping and open
   facts OF-L1…OF-L4). Validation, review loop, checksums, and catalog
   writes remain untouched; upstream `codex_runner.py` validators are the
   unchanged gate for both implementations. Engine adjudication
   (sensenova-u1 vs sensenova-infographic vs comfyui-flux) is pending the
   `station/eval/` plate matrix + owner visual review.
3. **Microframe display node (planned, D-018)** — fold the display node
   into the controller per `station/README.md` disposition table; new
   owned modules `micro_node.py` / `micro_pack.py` with golden-pack tests;
   `detect_inky_display()` stubbed (fixed 1600×1200), `show_on_inky()`
   replaced by the 960,000-B content-addressed packer, event reporting
   collapsed in-process with identical heartbeat records.

Until patches ②/③ land, this tree is upstream @ `15eefcc2` minus the
demo catalog, and nothing here has been edited.
