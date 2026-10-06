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

## Wave 3 — infographic@50 + autonomous correction loop (2026-10-06)

Autonomous loop (all via the vendored `LocalStackBackend`, no hand-written
instructions — the edit prompt IS the reviewer's own `correction_findings`):

| Attempt | Path | S | A | T | C | Cor. | Elapsed (img jobs) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| t4 | fast-8 generation | 2 | 3 | 1 | 3 | 10 | 415 s |
| t7 | edit #1 (hand-written instr.) | 4 | 4 | 1 | 4 | 7 | 240 s |
| t9 | edit #2 (reviewer's findings) | 4 | 4 | 1 | 3 | 9 | 101 s (warm) |

Reviews: 97 s / 53 s (chat cards). Scoreboards in
`artifacts/review-t{4,7,9}-parsed.json`, `artifacts/loop-demo.json`.

Reading:
- **Biology converges.** Anatomy/species climbed 2→3→4 on the reviewer's own
  findings (face wash, head-inset red band, bill proportion acted on);
  t9 even gained the "Picidae" family label unprompted.
- **Ink does not.** `text_accuracy` is 1 on every attempt; fine-grain text
  reshuffles rather than converges (t9: habitat perfect, Hairy-woodpecker
  bullet perfect, one bullet rotted to "Theminty biöd…", ruler tick values
  regressed to "125 cm (≈6 cm)"). Correction lists grew 7→9 — whack-a-mole.
- The deterministic gate (all scores ≥4, including text) is therefore
  impassable by pure iteration → owner decision pending: hybrid
  deterministic text compositing (recommended) vs staying generative.

Operational note: an image request racing a llama-swap model swap returns
`HTTP 500 {"src":"llama-swap","error":{"message":"unspecific error: group:
model unloaded"}}` (hit live during t8 prep) — joins the 404 redeploy
windows (OF-L3) as a transient the backend must retry.

t8 (infographic at 50 steps — fair-recipe check after t6 ran fast-8):
*pending*; `run_loop_demo.py` bug note: first run crashed on a
double-`chat_model` kwarg before firing, t8 solo re-run with swap-conflict
retry is in flight.

## Provisional engine recommendation (superseded by owner adjudication)

`sensenova-u1` leads on species accuracy, composition fidelity, and layout
maintenance across generate + edit; the infographic finetune shows stronger
design fluency at 50 steps (t8 pending). FLUX is unfit for the plate
contract (aspect squashing, layout ignorance, species chimeras). All three
remain available as `[local_stack].image_model` choices.
