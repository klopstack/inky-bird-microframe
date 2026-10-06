# station/eval — local-stack backend evaluation

Evidence ledger for the AI-backend route (docs/DECISIONS.md D-023). Every
verdict here is a measurement on the live stack (2026-10-06 unless noted),
run from the owner's laptop over the LAN against llama-swap at
`http://192.168.3.96:8080/v1`. Artifacts live in `artifacts/`; reproducible
scripts at this directory's top level. Pilot species: Downy Woodpecker
(taxon 792988 — the species detected on this station's first day,
station/STATION.md).

## Fixture provenance

- `artifacts/downywoodpecker-taxon.json` — iNaturalist taxon 792988 (id/name
  from `api.inaturalist.org/v1/taxa?q=Dryobates+pubescens`; descriptive text
  from the Wikipedia REST summary).
- `references/dowwoo-ref{1,2,3}.jpg` + `references/manifest.json` — iNaturalist
  observations 406251674 / 406243925 / 406243037 (CC-licensed; hotlinked
  high-res endpoints returned 403, so the API-provided display sizes are
  used; adequate for conditioning/review).
- `artifacts/profile-low.json` — the profile produced by wave 1 (below),
  validated by the upstream `parse_species_profile`.

## Wave 1 — mechanics (2026-10-06)

| Test | Result | Evidence |
| --- | --- | --- |
| llama-swap health/catalog | OK; catalog: Qwen3.8 + Qwen3-14B-INT4 resident (text-modality metadata), chandra-ocr-2, comfyui-flux, jina-embeddings-v5-omni-small, sensenova-u1, sensenova-infographic | `/v1/models` dump (session log) |
| Chat smoke, Qwen3.8 | WORKS; reasoning model by default (39 of 43 tokens spent reasoning on a trivial prompt) — `max_tokens` must budget thinking | raw envelope in session log |
| `reasoning_effort: "low"` | Accepted natively by vLLM (171 reasoning tokens on the smoke; 1,719 on the profile task) | `artifacts/profile-low-meta.json` |
| `chat_template_kwargs.enable_thinking=false` | Accepted; 0 reasoning tokens, 3× faster; DEGRADES complex instruction-following (profile preamble, no JSON) — do not use for the structured passes | smoke + `artifacts/profile-nothink-raw.txt` |
| `response_format` json_schema | Honoured server-side; the upstream schemas constrain output shape (without it, Qwen3.8 invented a list-shaped `measurements` on two separate attempts) | `artifacts/profile-{nothink,think,low}-raw.txt` |
| Vision (Qwen3.8) | WORKS: controlled 32×32 quadrant stimulus classified correctly in both thinking modes (0.4 s off / 1.1 s on). Catalog metadata claiming text-only is contradicted by behaviour (OF-L2) | session log (known-stimulus probes) |
| Profile pass (Qwen3.8, low, json_schema) | PASS through the untoued upstream validator: 2 independent allowlisted sources (allaboutbirds.org, audubon.org), 6 field marks, 4 palette, 32.5 s | `artifacts/profile-low.json` |
| t2 · FLUX mechanics | OK: 1024², 28 steps, 141.2 s incl. swap-in | `artifacts/t2-flux-lighthouse-1024-s28.png` |
| llama-swap redeploys | Transient 404 windows observed twice mid-session (owner confirmed live updates); image jobs must retry (OF-L3) | session log |
| `sensenova-infographic` weights | Missing at probe time (ComfyUI error listing `Local \| SenseNova-U1-8B-MoT-Infographic-V3` as absent); owner provisioned same day; entry works thereafter | `artifacts/t1b-infographic-error.json` |

## Wave 2 — the plate matrix (2026-10-06)

Real `plate_prompt` (delivery-procedure tail stripped for the API transport —
named transport adaptation), 1200×1600 request (adapters snap to 1760×2368),
`enhance=false` (verbatim prompt).

| Job | Engine/recipe | Mechanical | Quality (author's visual QC) | Review gate (`_parse_review`) |
| --- | --- | --- | --- | --- |
| t4 | sensenova-u1, fast-8 | OK 415 s, 1760×2368 | BEST: identity correct (short bill, nape patch, barring), full field-journal composition, palette swatches + "SCHEMATIC — NOT TO SCALE" verbatim; text rot in habitat/field-mark bodies, ruler ticks incoherent, yellow face wash | S2 A3 T1 C3, passed=false, 10 correction findings |
| t6 | sensenova-infographic, fast-8 | OK 804 s, 1760×2368 | richest design language (inset figures, rulers as motifs) but cramped, duplicated garbled Behavior block, wrong red ventral, glyph-soup title band, "United Staes"/"Canaaa", weight unit "≈10–34 cm" | S2 A3 T1 C2, passed=false, 8 corrections |
| t5 | comfyui-flux, 28 steps | OK 174 s but SQUASHED TO 1024² (aspect request ignored) | REJECT: layout contract ignored (no title/panels); species chimera (spiked crimson crown + forehead, pileated-length bill, downy bars) | S1 A3 T2 C3, passed=false |

Review-pass validation: all three `review_plate` runs went through the
vendored `LocalStackBackend` (Qwen3.8 vision, `REVIEW_SCHEMA`, `effort=low`)
and produced gate-clean JSON; the reviewer caught every naked-eye defect
PLUS: head-inset red crown band, wing-inset solid crossbands vs scalloped
spots, bill-length Downy/Hairy distinction, the weight unit slip. Its
`correction_findings` are directly usable as edit instructions.
Scoreboards: `artifacts/review-t{4,5,6}-parsed.json`.

## Wave 2d — the correction loop (2026-10-06)

`t7 = POST /v1/images/edits` (through llama-swap) on the t4 plate, 50 steps,
hand-written instruction targeting: habitat paragraph, six field-mark
bullets, ruler, face wash. **Route verified → `[local_stack].edit_capable =
true`.** Result (240 s):

- REPAIRED: habitat paragraph now clean legible English (word-perfect vs
  instruction); face wash gone; layout/title/palette swatches/specimen
  position preserved (non-regression holds).
- PARTIAL: 4 of 6 bullets clean; bullet 5 silently dropped; bullet 6
  half-garbled; wingspan summary line still corrupt; ruler header fixed
  ("14–18 cm (5.5–7 in)") but tick values still incoherent; primary
  specimen texture softened (50-step re-diffusion drift).
- Conclusion: large-text-block repair works; fine-grain small text
  converges only probabilistically → iterations required (IBF's bounded
  attempts are the design answer); deterministic text-overlay is the
  fallback if convergence stalls.

Artifact: `artifacts/t7-u1-plate-corrected.png`.

## Wave 3 — (pending) fair infographic comparison + autonomous loop

`run_loop_demo.py`: t8 = infographic at 50 steps (t6 ran on the fast-8 path
only); then the AUTONOMOUS loop on t7: `review_plate(t7)` → its own
`correction_findings` → `generate_plate`(edit) = t9 → `review_plate(t9)`.
Records the score delta between correction attempts. Results to be appended
here with `artifacts/loop-demo.json`.

## Provisional engine recommendation (superseded by owner adjudication)

`sensenova-u1` leads on species accuracy, composition fidelity, and layout
maintenance across generate + edit; the infographic finetune shows stronger
design fluency at 50 steps (t8 pending). FLUX is unfit for the plate
contract (aspect squashing, layout ignorance, species chimeras). All three
remain available as `[local_stack].image_model` choices.
