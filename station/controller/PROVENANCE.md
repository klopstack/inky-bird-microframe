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
patches applied:       patch ② (AI backend seam, D-023) — see below
everything else:       byte-identical (verified with `diff -rq`
                       --exclude=.git --exclude=catalog --exclude=PROVENANCE.md)
```

Known-red upstream tests in the slim vendored tree (verified 2026-10-06:
all four PASS in the full reference tree, fail only for the absence of the
excluded demo catalog — a consequence of the exclusion, not of any patch):

- `tests/test_catalog.py::test_approved_seed_has_valid_checksums`
- `tests/test_cli.py::test_status_validates_without_rewriting_catalog_data`
- `tests/test_documentation.py::test_internal_documentation_links_and_anchors_resolve`
  (two README links into `catalog/species/…/portrait.png`)
- `tests/test_publisher.py::test_repository_seed_catalog_is_publishable`

Everything else in the upstream suite is green, including the 21 new seam
tests (`tests/test_backends.py`) and all pre-existing `test_controller.py` /
`test_codex_runner.py` / `test_config.py` tests unmodified.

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
2. **AI backend seam (IMPLEMENTED 2026-10-06, D-023)** — wraps the existing
   `CodexRunner` behaviour (sandboxed tmp dirs, `prompts.py` prompts,
   schema-constrained outputs, file artifacts) behind the `GenerationRunner`
   interface; the Codex path stays the literal upstream construction so the
   tests' `controller.CodexRunner` injection point is untouched. Hunks:
   - new: `src/inky_bird_frame/backends.py` (interface, `CodexBackend`
     delegation, `LocalStackBackend` over the owner's local LLM stack,
     factory; imports the upstream parsers `_parse_review` /
     `parse_species_profile` so both backends share the gate);
   - new: `tests/test_backends.py` (21 tests, mocked transport);
   - `config.py`: `LocalStackConfig` + `backend` / `local_stack` on
     `ControllerConfig` + `[local_stack]` parsing (marked hunks);
   - `controller.py`: construction dispatch + two generator-description
     read sites (marked hunks, `getattr`-guarded so upstream-style test
     fakes keep working).
   Engine adjudication (sensenova-u1 vs sensenova-infographic vs
   comfyui-flux) is pending the `station/eval/` plate matrix + owner
   visual review; `[local_stack].edit_capable` stays false until the
   stack's image-edit route is verified live.
3. **Microframe display node (planned, D-018)** — fold the display node
   into the controller per `station/README.md` disposition table; new
   owned modules `micro_node.py` / `micro_pack.py` with golden-pack tests;
   `detect_inky_display()` stubbed (fixed 1600×1200), `show_on_inky()`
   replaced by the 960,000-B content-addressed packer, event reporting
   collapsed in-process with identical heartbeat records.

Current state: upstream @ `15eefcc2` minus the demo catalog, plus the marked
patch ② hunks above. Patch ③ is pending.
