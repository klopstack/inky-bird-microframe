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

Owner rulings / observations (2026-10-06):
- Green-light for the **hybrid deterministic text-compositing** attempt
  ("could work well … depends on how the text is flowed around the
  drawing") → the adopted design sidesteps flow: fixed plate partition
  (text column | specimen zone | ruler strip | palette dock), model
  confined to the specimen zone, decorative insets dropped from the
  contract (see wave 4).
- Persistent defect the machine review missed: t4/t7/t9 all render a
  mirror-symmetrical "head study" inset with **beaks on both sides of the
  head** (owner-spotted 2026-10-06). The reviewer flagged the inset's red
  crown band and ochre ear patch in t4 but never the bilateral beak — a
  concrete OF-L4 correlated-blindspot datum (human QC also under-called
  it as "odd head study"). Dropped by the no-insets contract, not chased
  by iteration.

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
OK on first attempt, 848 s (includes swap-in), 1760×2368. Review gate
(via the vendored backend): **S2 A3 T1 C3, passed=False, 9 correction
findings.** Reading: the 50-step recipe unlocks the finetune's text
capacity dramatically vs t6 — title block, measurement lines, palette box
and most captions are real legible English — but rot still survives in
pockets (weight "0.7–1.2 z", Behavior tail degrades to pseudo-Latin,
bogus iNat obs IDs), and the gate floors `text_accuracy` at 1 exactly as
on every other plate: *any* corruption anywhere in the ink fails it.
Anatomy slipped (buff underparts, crimson rump patch — red must be nape
only) and the reviewer caught both, independently of author QC. Net: the
richest DESIGN in the matrix, but neither accuracy nor text cleared the
bar at any recipe tried. Scoreboards: `artifacts/review-t8-parsed.json`.

## Wave 4 — hybrid deterministic compositing (2026-10-06, in progress)

Owner ruled 2026-10-06: attempt the deterministic text-compositing route
(green lit, "depends on how the text is flowed around the drawing") and
flagged the persistent mirror-beak head inset on t4/t7/t9 (survived two
edit passes, author QC, and the model review — OF-L4 datum).

Adopted design (sidesteps text-flow-around-art entirely): the plate is a
FIXED PARTITION — title band / left text column / centre-right specimen
zone / right ruler strip / palette dock. The model owns the specimen zone
only (prompt: no lettering, no insets, no frame, left third + right edge
kept blank paper, nothing into the bottom fifth). All text panels are set
by a deterministic compositor from the VALIDATED profile, so text accuracy
stops being stochastic. Lettering is HAND-LETTERED per owner's reference
plates ("neatly handwritten"): OFL faces in `fonts/` (Caveat default,
Kalam, Liberation Serif fallback; FONT_LICENSE_NOTE.md). Decorative insets
dropped from the contract (source of the mirror-beak defect class).

Prototypes (retrofit: compositor wipes text zones on existing plates):
`composite_prototype.py` → `proto-t{4,9}-…-caveat.png`. Verdict: the text
zone reproduces the field-notebook look with machine-exact profile data;
known retrofit artefacts (clipped beak tips on t4/t9, stray model-ink
fragments at erase boundaries, "14" tick shadowed by the inches line)
vanish in production flow where the model draws no text at all.

`run_illo_demo.py` is the production run: illustration-only generation
(zone prompt) → compositor → the untouched `_parse_review` gate.
Diagnostics note: the first t10 fire 404'd four times on `POST /v1/images`
— author path typo, the route is `/v1/images/generations` (backends.py
L517); NOT a stack event (the genuine redeploy 404 windows and the
swap-race 500 remain the OF-L3 classes).

Results (all through the real gate):

| Plate | Pipeline state | S | A | T | C | passed | Cor. |
| --- | --- | --- | --- | --- | --- | --- | --- |
| t10 | prompt v1, compositor v1 (bad ruler) | 5 | 5 | 4 | 3 | false | 1 (ruler direction + endpoints — my compositor) |
| t10b | prompt v1 illo, compositor v2 (ruler from profile, upward, 14–15; tonal-envelope wipe) | 5 | 4 | 5 | 4 | **TRUE** | 0 |
| t11 | prompt v2 illo (45 %-line bill constraint, profile forbidden), compositor v2 | 4 | 3 | 5 | 4 | false | 2 (bird shift right — bill clipped harder; facial blot → thin stripes) |

Reading:
- **FIRST GATE-PASSING PLATE IN PROJECT HISTORY** (t10b): the
  deterministic composite makes `text_accuracy` = 5 by construction
  (T5 on both composites), the ruler/palette/caption can never rot, and
  the gate now judges what it was always supposed to judge — the drawing.
- Residual variance is purely model-side and bounded: specimen framing
  (beak clipping when the bird crowds the zone — reviewer names the fix
  precisely) and occasional facial-pattern smearing. Correction loop on a
  composite plate = regenerate/edit the ILLUSTRATION until the gate
  passes; the deterministic panels cannot regress. Steady-state cost
  expected 1–3 generations per plate (vs. unbounded text roulette).
- Prompt v2 lesson: the quantitative "bill tip right of the 45 %-width
  line" constraint BACKFIRED — t11 clipped the bill harder than t10
  (head driven against the boundary, enlarged subject). v3 phrasing
  should be qualitative ("ample blank paper left of the full head").
- Compositor v2 fixes, both validated by the gate: ruler span parsed from
  the profile length string (`parse_cm_range`), values increasing bottom→
  top, endpoints labelled (t10's single correction was this); wipe now
  modulates the flat paper fill with the image's tonal envelope (large
  Gaussian blur ×, corner-referenced) so the model's vignette survives
  and the rectangular panel seam largely disappears (author QC; t10b).
- Author-QC defect the review passed (OF-L4 datum №2): t10/t10b bill tip
  is clipped by the column wipe (straight vertical cut at the zone
  boundary) — scored A4/A5 anyway. Production fix = zone-obedient
  generation (prompt v3) or a compositor guard that refuses to wipe
  pixels carrying high-contrast stroke content.
- Anomaly (timing, unexplained): t11's generation round-trip was 11 s vs
  t10's 196 s warm; SHA-256 differs (genuinely new pixels) and the review
  graded it as a fresh plate. Image-slot elapsed time is not a reliable
  workload indicator on this stack; do not alarm on short durations.
Artifacts: `t10{,b}-…`, `t11-…`, `review-t{10,10b,11}-parsed.json`,
`prompt-plate-illo-attempt{1,11}.txt`.

#### Wave 4.2 — transparent grounds + silhouette flow (owner-directed, 2026-10-06)

Owner steer: no vellum panels at all ("background completely transparent")
AND text that *flows around* the artwork (e.g. the bill). Implemented in
`composite_prototype.py`: `--alpha 0` (no veil) and `--flow` — a
scanline free-interval layout (`River`): thresholded+dilated dark-ink
map (2x downscaled) defines occupied cells; each paragraph line wraps to
the widest clear run on its band, so text rivers around intrusions;
per-line ink inverts to cream where the backdrop under the line is dark
(implemented, never triggered — the dodge was total); dock chips flow
into the first clear windows (survive the stump).

| Plate | Ground | Layout | S | A | T | C | passed |
| --- | --- | --- | --- | --- | --- | --- | --- |
| t10c-a65 | vellum α=.65 | static | 5 | 5 | 5 | 4 | true |
| t10e-naive | **transparent** | static | — | — | — | — | (bill fit the gap; no proof of collision) |
| t11e-naive | transparent | static | — | — | — | — | COLLISION: bill spears the Habitat line 1 |
| t11e-flow | **transparent** | **silhouette flow** | **5** | 4 | **5** | **5** | **TRUE** |

Reading: full transparency is viable because FLOW absorbs the intrusions
the panels used to hide — t11's bill (driven into the column by prompt
v2) is dodged line-by-line and the result reads as hand-laid field
notes. Best card of the session (C5); the gate verified every text line
and the ruler outright. Residual: the staircase under the bill packs a
half-lead loose (polish: stagger lines on a half-lead grid near
obstacles); A4 deduction is drawing-side (broadened whitish eye mask —
feed to an illustration edit). Consequence for the brainstorm menu:
direction 1 (deterministic flow) is the production core; direction 2
(collisions → edit-the-intrusion) drops to OPTIONAL refinement;
direction 3 (glyph-level micro-highlights) stays armed as the fallback
never triggered; direction 4 (masked conditioning) parked until the
adapter grows ControlNet/init contracts.

Known prototype bugs already fixed: dock swatch colour lookup lost its
word-fallback (crimson rendered grey); flow bullets lost the hanging
indent. Production-module backlog: two-tier label/value lettering,
tighter near-obstacle packing, per-panel auto-α guard if future
specimens bleed dark ink that flow cannot dodge.

## Provisional engine recommendation (superseded by owner adjudication)

Under the PRE-compositing (pure-generative) design, `sensenova-u1` led on
species accuracy, composition fidelity, and generate+edit layout
maintenance; the infographic finetune showed stronger design fluency and,
at 50 steps (t8), the most legible text of any run — but its anatomy
drift (tan underparts, red rump) and residual text rot keep it gate-red.
FLUX is unfit for the plate contract (aspect squashing, layout ignorance,
species chimeras).

Under the wave-4 hybrid design the criterion shifts to what the model
renders INSIDE THE SPECIMEN ZONE (drawing quality) plus zone-obedience to
the illustration prompt — an axis the matrix hasn't measured yet; t10
starts it on u1. All three remain selectable via `[local_stack].image_model`.

## Wave 5.2 — plate grammar iteration (compositor, 2026-10-06)

Not a model-matrix run: owner grammar revision of the hybrid compositor
(D-025). Changes vs t11e-flow (baseline, PASS S5A4T5C5): page-centred
title; Behavior relocated upper-right, River-flowed around the hero;
wing/head studies grown to ~66% combined width and SILHOUETTE-CUT from
their own grounds (blend-in, compositing-only); palette stamps
label-free in a 2x2-2x3 grid under the gauge; inter-section spacing >=
1.5 line-heights; hero-ink audit of study zones (fires on the t11 hero:
31.8% dark in the head-study zone — expected, hero predates the zone;
phase-2 hero prompt will carry the exclusion).
New module `plate/reword.py`: LLM "reword to fit" (owner: model rewords,
no ellipsis) — Qwen3.8 + validated + cached; LATENT for the Downy
fixture (every section fits as-written; e2e renders hermetic).
Golden suite 28/28 green (unit: scale/grid/river/reword-stubbed/imaging
anchors measured 2026-10-06; e2e: double-run byte-identity on the new
grammar). Previews: proto-t11-u1-illustration-{caveat,kalam}-a0-flow.png.
Pending owner: face + layout veto, then phase-2 conditioning grid.

## Wave 5.3 — owner adjudication + study-zone repairs (2026-10-06)

Owner on the W5.2 previews: caveat face preferred (LOCKED); study placements
right but "much too small — use the available space"; head-silhouette cutout
had eroded interior ground-tone regions (white throat/crown) so the hero
branch showed through; the background behind the studies needs "a soft
cutout of some kind, more space around the head".
Implemented: band grown to y 0.830-0.958 (subjects were height-clamped;
column floor rose to 0.826H, fit_pen absorbs denser profiles); silhouette
segmentation gained boundary-flood-fill hole closing (interior near-plumage
keeps its alpha); `carve_zone` soft feathered pocket under each study
(86% toward paper, margins 26/44) runs after the audit so violations still
warn. Goldens 30/30 (hole-closure + carve-pocket + re-measured silhouette
anchors). Preview: proto-t11-u1-illustration-caveat-a0-flow.png.
Note: hero tail still grazes the gauge strip lower-right (inherited from
t11); the phase-2 hero prompt keeps bottom-right clear per the no-draw
contract.

## Wave 5.4 — reference-scale studies + collage ruling (2026-10-06)

Owner on the W5.3 previews: tail grazing the gauge strip is "aesthetically
pleasing" (keep; no forced exclusion); the carve zone "reads as too
artificial on a page that otherwise looks almost handmade" (remove); study
captions go, and the studies must grow further — supplied the upstream
REFERENCE PLATE as the relative-scale yardstick (its studies run ~19% of
page height to near the bottom edge, uncaptioned, detail-view sized).
Shipped: band y 0.780-0.975 H with identical horizontal placements; no
captions; column floor 0.770 H (fit_pen absorbs denser profiles);
carve_zone + constants + compose wiring + golden excised; zone audit
demoted to an informational "collage intent" note. Own-QA catch: card-like
halo around the wing paste traced to edge vignette dragging the border
median — fixed via bg_color bright-cluster (true-paper) estimation and
lo 12->22 (the hi ramp retires; hole-fill owns interior protection).
Result: wing study ~500x460 (reference scale), head study full detail.
Residual: faint wing halo from the legacy t12 asset's own vignette —
eliminated by the phase-2 transparent-ground regens. 29/29 goldens.
Preview: proto-t11-u1-illustration-caveat-a0-flow.png.

## Wave 5.4c — study paper exactly page-coloured (2026-10-06)

Owner: the handmade-paper-like border around the studies is kept, but the
background must be _exactly_ the colour of the page. Shipped `match_paper`
(per-channel multiplicative white-balance, 256-entry LUTs, deterministic)
wired into `paste_study` before segmentation: the study's own paper (its
bright-cluster bg) transfers onto the plate paper — pure paper pixels land
exactly (golden verifies +/-1), ink invariant, midtones unify into the page
palette. Supersedes the old 7% `tint` blend (retired). Pre-alpha studies
(production transparent-ground regens) get the same recolour with their own
alpha honored. Legacy t12 vignette residue falls inside the page palette.
30/30 goldens. Preview: proto-t11-u1-illustration-caveat-a0-flow.png.

## Wave 5.4e — ramp restored, band to the page edge (2026-10-06)

Owner: in the last two iterations the cutout started removing portions of
the head again, and there was still a lot of space between the studies and
the bottom of the page. Root-caused both: (1) the binary-threshold
experiments bracket the failure modes — lo=22 lets the enclosure flood leak
through faint contour (head-interior erosion, the regression seen); lo=10
paints the study image's paper texture (deviations >10 from paper) opaque
(hard card, PNG border visible). Restored the wave-5.3 graded ramp
(12..44): any nonzero alpha blocks the flood (faint contour seals,
interiors survive), light linework persists, texture stays near-transparent
— stacked on the true-paper ground estimate + exact page recolor, so any
residual veil lands in the page palette. (2) Band bottom extended to
0.984 H; the studies now sit at the page bottom, reference-style. New
regression golden (faint-contour leak test; empirically verified it
collapses under the old lo=22: centre alpha 255 at lo<=10-regime vs 0 at
22). 31/31 goldens. Preview: proto-t11-u1-illustration-caveat-a0-flow.png.

## Wave 5.4f — shrink-wrap + compositor freeze (2026-10-06)

Owner: shrink-wrap / auto-crop the study images before applying them; and
step back: "we might be hyperfocusing on fixing this with images generated
with suboptimal parameters, so we should stop doing that."
Shipped tight_crop (escalating-detach rule: alpha threshold 96 -> 224 in
steps of 32 until the bounding box detaches from every image border by
>= 8 px; pad 8; alpha untouched; conservative max-threshold box for
legitimate full-bleed subjects; no-op when no definite content). Measured
effect on t12: wing 2368x1760 frame -> 2251x1712 content (paste 556x422,
+14% linear vs the frame-fit); head 2048^2 -> 2021x1821 (paste 518x466,
fills the box height, +32% linear). Goldens +2 (shrink-wrap padding;
border-artifact escape) -> 33/33.
Per the owner's redirection the COMPOSITOR IS FROZEN here (D-028): the
remaining quality debt (paper texture, vignette, dagger bill, teardrop
spotting) is generation-side debt, discharged by phase-2 regens under the
D-028 flat-ground generation contract (#FAF7F0, untextured, no edge
effects; alpha=0 preferred where supported) + a deterministic
`ground_flat` gate precondition.

## Phase 2 kickoff — t13 conditioning grid (2026-10-06)

Grid ran 40.7 min: per subject, A = prompt-only (/images/generations,
8-step) vs B = reference-conditioned (/images/edits, 50-step, priority ref
first); every attempt journaled; ground contract enforced per D-028
(studies gated, hero exempt per rider 3).

| job | ch | att | s | sigma | verdict | notes |
|---|---|---|---|---|---|---|
| t13-hero-a | gen | 1 | 12 | 0.83 | PASS | flat — superseded by paper re-run |
| t13-hero-b | edit | 1,2 | 558 | 26.4 | DEGRADED | refs' outdoors leaked into the frame; superseded |
| t13-wing-a | gen | 1 | 186 | 1.17 | PASS | best fan spread; "INSET:" text bleed + hairline frame + white fleck |
| t13-wing-b | edit | 2 | 295 | 1.50 | PASS | clean, warmest tones; compact oval |
| t13-head-a | gen | 1 | 123 | 1.34 | PASS | clean bill tip; "BILL STUBTTT" label + arrow |
| t13-head-b | edit | 1 | 153 | 1.44 | PASS | right proportions; blunted bill-tip nub |

Findings:
- Flat-ground contract HELD on all four studies (sigma 1.2-1.5) — the t12
  vignette pollution is gone at the source. Transport flakes on the edit
  channel self-healed via retries (hero-b lost; the others survived).
- Text-bleed bug (mine): the phase-2 prompt rewrite had dropped the t12
  "ABSOLUTELY NO text" clause and left high-salience trigger tokens
  ("plate INSET:", triple "STUBBY") — the model transcribed them. Clause
  restored on all bodies; "INSET" purged. Lesson journaled: prompt tokens
  are drawable; keep descriptors in anatomy context and the no-text
  clause unconditional.
- Blunted bill tip (owner-reported on t13-head-b): conditioning
  inheritance — the pd-male-front reference photo's tip is soft/ambiguous
  at its resolution; the edit channel copied the ambiguity. Fix: burtonsville
  (closed, short, crisply pointed bill) as primary ref + "clean closed
  point at the tip" clause.
- Wing coloration shape question (owner): the black-marking shape differed
  from "most specimens I have seen" — RESOLVED as faithful to the
  test1.jpg specimen (individual phenotypic variation in downy
  barring); no palette change (owner was initially surprised, not
  dissatisfied).
- Owner: t13-hero-b "finally starts to look like a downy" (reference
  conditioning delivered on anatomy).
Fix wave (run_fix_wave.py, queued on the image slot): t13-head-b2 (new
head conditioning) + t13-wing-a2 (surgical correction of the wing-a
artifacts — first production-correction-path exercise).
Outstanding: hero paper-contract re-run (in flight), fix wave, assembly,
real review_plate gate, final owner verdict.

### Paper re-run + QC automation layer (same day)

Hero paper re-run completed 27.5 min: hero-a LANDED ON PAPER
(sigma=26.45, textured+vignetted ground — in-scope per D-028 rider 3;
supersedes the flat gen). hero-b NO_IMAGE: sensenova-u1 had been swapped
UNLOADED, so the 50-step edit triggered a load/swap and the server dropped
the connection mid-transfer (six ReadErrors across both attempts; runner
retries exhausted). Stack probed afterwards: endpoint healthy, u1 unloaded
(load cost falls to the next job). Re-queued as head of the
t13-hero-b -> fix-wave chain.

Owner directive (2026-10-06): defect catching must land automatic, not via
human interventions. Response: two autonomous preconditions shipped in
qc_checks.py, layered cheapest-first:

- border_ink (PIL, zero model cost): dark_frac / ring_deficit / edge_frac.
  Gated for studies; descriptive for heroes (legal paper texture reads
  dark 0.63 / edge 0.79 on t13-hero-a — would false-fire any gate).
  Complementarity proven with ground_flat: the t12 vignette class escapes
  ring_deficit (0.8) but is caught by sigma (4.17) and vice versa.
- artifact_probe (ONE Qwen3.8 vision call, temp 0, strict JSON): spurious
  text + rule-straight structural artifacts (hairline/inset frames,
  registration marks, halos, watermarks). Raw assets only; NEVER on
  composed plates (grammar text there is intentional; plate-level text
  correctness belongs to review_plate).

Live validation 5/5, incl. false-positive traps:
- wing-a FLAG: text "INSET:" (0.98) + "thin rule-straight rectangular
  border inset a few pixels from all four edges" (0.92) — the hairline
  frame that every pixel heuristic provably misses (frame ink ~230 on a
  232 ground: deficit 0.3, edge 0.0).
- head-a FLAG: FIVE garbled prompt fragments (0.99) — MORE contamination
  than human review had logged (one label). The machine over-caught the
  eye; that is the property we need.
- wing-b CLEAN (0.97); t11 textured legacy hero CLEAN (no grain/halo FP);
  t13 paper hero CLEAN (no vignette/frame FP).

Resulting layers: ground_flat + border_ink (deterministic, 0-cost) ->
artifact_probe (asset-level vision) -> review_plate (plate-level anatomy/
species/text/composition; existing vendored seam carrying
correction_findings / resolved_corrections) -> correction loop (findings
-> templated re-edit -> re-QC to green or retry cap). The hand-written fix
wave is a MANUAL instantiation of that loop; phase 3 promotes the
templated form. Human seats retained: aesthetic rulings, final verdict.

### Paper heroes landed (2026-10-06, evening)

hero-b paper re-run: attempt 1 lost to three consecutive transport deaths
during the u1 load (176/183/178s), attempt 2 cleared in 403s — the retry
policy absorbed the swap turbulence exactly as designed. Result on paper:
sigma 14.36 (soft, even texture) vs hero-a paper sigma 26.45 (dense fiber
grain). Border metrics (descriptive, unscored per rider-3): hero-a
dark 0.63 / edge 0.79 (heavier ageing, distinctly yellower than the
#FAF7F0 page substrate — a composited tonal step); hero-b dark 0.07 /
edge 0.60 / deficit 3.4 (gentler mottle, closest-to-page tone of any
candidate yet).

Visual read (preliminary, owner adjudicates): hero-b keeps the
reference-conditioned anatomy the owner endorsed ("finally starts to look
like a downy") PLUS watercolor wash character, warm sooty tones (the
test1 fidelity axis), and the subtle paper the rider-3 contract asked
for. hero-a is crisper/graphicier (jetter blacks) and its ground is
noticeably aged-yellow vs the page. Note: crown-red sits posterior in
hero-a (male-position), anterior in hero-b (female-position) — both
acceptable for a species-general plate. LEAN: hero-b.

Slip journaled (D-022 honesty): the chained background command used
`exec` on the first stage, which replaced the shell and silently dropped
the fix-wave stage — caught at notification (absent output), re-launched
standalone. Lesson: no `exec` inside chains; verify stage outputs at
completion, not trust.

### Server maintenance outage + fix-wave relaunch (2026-10-07)

Owner rebooted/maintained the inference server overnight; the previous
fix-wave process died mid-run (shell tracking lost: Shell.NotFoundError).
Forensics from disk: the wave reached head-b2 attempt 2 (two prompt
stubs, 22:10/22:18) and never produced a PNG — the runner writes bytes
only on a successful decode, so NOTHING partial exists to invalidate:
t13-head-b2.png absent, t13-wing-a2.png absent, wing-a2 never dispatched
(no prompt stub). No zombie runners (pgrep clean). Endpoint re-probed OK
(service freshly registered); full fix wave relaunched as a single
process. Cold start: both models unloaded post-reboot, so head-b2 pays
the u1 load on top of its edit budget.

Staged while it runs: run_final_qc.py — the one-command finalist sweep
(ground_flat + border_ink + artifact_probe over all seven candidates,
missing-file tolerant, exit-code meaningful). The post-landing pass is
mechanical from here; no eye-balled QC in the critical path.

### Hero verdict (owner, 2026-10-07)

HERO SLOT CLOSED: t13-hero-b (paper, reference-conditioned) selected.
Owner, verbatim: "B is the obvious pick. it looks far more like a
downey than A does." The reference-conditioned edit preserved the
endorsed anatomy AND gained the paper contract (sigma 14.36, subtle
mottle, closest-to-page ground). hero-a retained on disk as record;
its crisp/graphic style and aged-yellow ground are noted as the losing
axis. Outstanding: wing slot (wing-a2 corrected vs wing-b backup) and
head slot (head-b2 reconditioned vs head-b backup), closing when the
relaunched fix wave passes run_final_qc.

### Finale: sweep, winners, plate, REAL gate (2026-10-07)

run_final_qc sweep (0.7 min): ALL finalists green. wing-a is the lone
flag (INSET: + hairline frame — the known, superseded defect; the
detector re-caught it exactly, confirming repeatability). Upgrade pairs
verified by eye (selection aid only — gates did the defect work):
wing-a2 preserves wing-a's superior fan spread with the correction
visibly clean; head-b2 shows the clean closed, crisply POINTED bill
(head-b's blunted nub is plainly different at the same scale).

Winners: hero t13-hero-b (owner verdict) + wing t13-wing-a2 +
head t13-head-b2.

Plate build: build_final_plate.py on the frozen wave-5.4f compositor.
flow=True OVERFLOWED (3322/1823): hero-b's centred ink mass + full
validated profile exceeded the River corridor. Rebuilt flow=False
(static column) — a frozen-grammar mode, no compensatory change.
Collage audits fired as designed (hero ink grazing head-study zone
26.9% — wave-5.4 owner ruling). Output: artifacts/plate-t13-final.png
(1760x2368).

REAL review_plate gate (vendored seam, Qwen3.8): PASSED, first try.
  species 5/5 | anatomy 5/5 | text 4/5 | composition 4/5
  location_free true | correction_findings [] | profile_conflicts []
Reviewer verified: bill "short stubby ... shorter than the head" (the
b2 fix confirmed by the gate itself); Hairy-vs-Downy separation
explicitly checked; both detached studies valid; numeric labels agreed
against profile AND published values; no place/coordinate leakage.
Citations journaled (allaboutbirds, audubon) — D-022 discipline held.

Loose threads journaled: (a) Behavior block's first line crosses the
branch/hero-head ink — reviewer scored composition 4/5 without flagging
it; if the owner objects, the fix is a wave-5.5 GRAMMAR ruling
(BEHAVIOR_BOX geometry), not asset compensation. (b) run_review_local
wrapper bug: the seam returns verification_sources as dicts, the
wrapper assumed objects — patched; parsed file rebuilt from the raw
(the LLM review itself had completed before the crash, raw on disk).

PHASE 2 OBJECTIVES MET: contract-clean regens, element corrections,
assembly, real gate — green. Awaiting the owner's final plate verdict;
then phase-3 promotion into the vendored tree.

## Wave-6 research: substrate-preservation experiment (2026-10-07)

Protocol (exp_substrate.py; transport recipe mirrored from
run_phase2_gen._call; raw crops/results + exp-S.png archived; triptychs
at /tmp/opencode/exp1-comparison.jpg, exp2-comparison.jpg for the
owner's visual call):
  gen master substrate S (1760x2368, 8-step, enhance off).
  Part 1: edit centre 1200 crop — "paint one small oak leaf, change
  nothing else". Part 2: edit 1400 crop with two dashed RESERVED zones
  — "small beetle upper area, keep dashed zones blank, leave dashes".

Numbers (CORRECTED block in artifacts/exp_substrate.json supersedes
first-run percentiles: targets were measured against the changed-pixel
count, not the population — sensor fixed, same images, zero model cost):
  Part 1: changed_frac 0.73 (full) / 0.40 (centre80);
          mean_over_changed 3.5 luma; pop p95 7; max 16;
          signed drift +1.9. VERDICT: WHISPER. Character identical
          (mottle pattern congruent panel-to-panel); shimmer is below
          the paper's own grain. Owner's "invisible change" hypothesis
          CONFIRMED for this pass.
  Part 2: global signed drift +6.3 luma (visible warm/brightness shift
          at 1x; mottle reshuffled). Ghost interiors: 99% of pixels
          <=14 luma (sparse local reflow, NO paint intrusion — spatial
          keep-out VALIDATED at content level). Boundary rings: sparse
          maxima ~130 = the dash lines themselves, REDRAWN by the model
          (it reinterprets given geometry).

Statistical function revision journaled (population percentiles,
changed_frac, signed drift added) — the diff_stats primitive is now the
pipeline's substrate-drift SENSOR (telemetry + retry-policy input).

Consequences (owner ratification pending on the pilot):
  1. Preservation is PER-PASS STOCHASTIC (whisper vs shout across two
     near-identical disciplines). It cannot be a structural reliance.
  2. => The escalation ladder degenerates: RUNG 2 (silhouette cutout
     pasted onto TRUE S) becomes THE architecture; rung 1 is retired as
     an optimization (its only benefit — model-paper micro-ageing around
     the subject — is below perception per Part 1); the measured delta
     demotes from branch point to JOURNAL TELEMETRY feeding the
     one-strengthened-retry policy. Simpler than the drafted ladder.
  3. Ghost reservations steer content (validated) but the model redraws
     provided geometry => production prompt inverts to "guidelines do
     not appear in the final painting" AND assembly performs a
     deterministic UN-DRAW: master-S pixels are copied back over the
     known dash corridor (we drew it; we own the geometry; zero model
     cooperation). Residual risk confined to the +100px margin band,
     which the later study pastes mostly cover.
  4. Dimorphism per owner design is unaffected (female head study and
     male hero are separate crops of S; no mutual exposure).
Next (proposed): full-species PILOT — real downy S, female head + wing
studies on S crops, ghost-marked hero crop, deterministic un-draw,
cutout assembly onto S — artwork-only composite presented for owner
adjudication BEFORE the mask/text investment.

### Pilot interruption + att1 head rejection (2026-10-07)

wave-6 pilot launched; head-female att1 (gen, unreinforced) LANDED and
was audited offline: machine green (ground_flat PASS sigma 1.267,
border clean, no text, sex correct - NO red, the reference-free
strategy worked for sex), EYE red on two counts: (1) bill LONG and
sparrow-like — the species-defining anti-mark (prompt demanded
eye-diameter length); (2) register drifted to dense-engraving/woodcut
vs the hero's watercolor wash. Asset quarantined
(pilot-head-female-att1-rejected-longbill.png); the head stage now goes
straight to the strengthened prompt (HEAD_FEMALE_REINFORCE: bill-length
imperative + wash-not-hatching register anchor).

Wing pass died to three transport deaths and the subsequent /v1/models
probe came back SERVICE_DOWN — the inference host itself is down, not
swap turbulence. Runner hardened while offline: call() now prints error
BODIES (were type-names only), and each stage uses call_stage = 2 stage
attempts x 3 transport retries (the run_phase2_gen.run_job policy).
Resume = one command, idempotent (head regenerates with the reinforced
prompt; wing/hero unaffected). Hierarchy note journaled: deterministic
preconditions are the FLOOR (this asset passed them), the reviewer
gate is the CEILING (it would catch the bill), and the anatomy middle
is where the eye currently sits.

### u1 reload, treatment arming, banked run (2026-10-07)

- att2 (reinforced gen control) LANDED, machine green (ground sigma 1.258,
  borders clean, no text, no red — sex holds), EYE red: the LONG
  sparrow-like bill RECURRED (2/2 gen attempts now miss the
  species-defining anti-mark) plus a minor ochre forehead smudge;
  register improved (fine linework + light wash). VERDICT RECORDED:
  prompt space cannot carry the Downy bill — the photograph is the
  primary carrier of that geometry. att1/att2 quarantined together
  (both *-attN-rejected-longbill.png); the A/B stands clean for the
  treatment.
- Death-row root cause identified: sensenova-u1 was UNLOADED during the
  wing pass (Qwen3.8 + Qwen3-14B-INT4 resident) — the six ReadErrors
  were load-contention, the head gen slipped a brief resident window.
  Dot probe forced the reload: PROBE_OK, u1 confirmed serving.
- Owner rulings: the plate is DEVELOPMENT-ONLY (upstream already
  ships a downy plate); the owner-supplied web photo is DEV-CLASS /
  non-redistributable, to be replaced with a provenanced asset before
  the integration suite; photo CONFIRMED Downy (not Hairy). Example
  gathering graduates to a PROMOTION PREREQUISITE; the pilot defines
  its minimum bar.
- Treatment arm wired: head = edit channel, female photo as anatomy
  conditioner, flat contract kept, bill imperative retained as
  secondary cue. Runner banks wing+hero while the photo is pending
  (holds u1 resident); the canonical composite only ever exists with
  all three figures — the headless state emits a labeled PARTIAL and
  exits 3.

### Female reference intake (2026-10-07)

Owner supplied two web photos from ~/Downloads (both confirmed on
disk, bytes verified against the originals):
web-female-head-dev.jpg (800x640, sha 7f15aa7c…) = PRIMARY head
conditioner; web-female-body-dev.jpg (2041x2858, "Jason Lapre"
watermark, sha 8c34b561…) = secondary (proportions/posture/covert
pattern). Both read female (no red nape); the body shot independently
confirms downy features (short stout bill, white-spotted coverts).
Manifest entries + harvest note carry DEV-CLASS /
non-redistributable / replace-before-integration. Head treatment is
now dual-reference: close-up carries the face pattern and bill
geometry, body shot carries proportions. Banked wing+hero run
continues; relaunch fires the treatment head + canonical assembly
once it lands.

### Backend swap: sensenova-u1 -> qwen-image (2026-10-07)

Owner swapped the generation backend to Qwen Image under major memory
contention; the old u1 path is retired for the duration. Findings:
- /v1/images/* routes unchanged; the handle is "qwen-image" (appeared
  in the roster only AFTER the swap — the first probe round bounced
  partly because the model wasn't registered yet; a 512px gen also
  answered under the legacy comfyui-flux handle that round, noted,
  not relied on).
- Response dialect differs: u1 returns OpenAI JSON b64; the comfyui-
  backed backend returns raw image bytes — call() now decodes both.
- EDIT dialect unknown: first round saw the proxy demand multipart
  for JSON payloads, then a 404 on the multipart attempt (captured in
  channel-probe.json round 1). Round-2 probe (in flight) tests
  qwen-image first across four formulations: json-b64 list,
  multipart field "image", "image[]", and the two-image conditioning
  shape the ref stages need.
- call() now dispatches model + edit_dialect (legacy u1 default
  byte-identical); u1-only params (steps/enhance) withheld for
  non-u1 models to avoid strict-schema rejects. Pilot addresses
  qwen-image under a LAUNCH GUARD: PILOT_EDIT_DIALECT must be pinned
  from the probe before it can fire.
- Contingency (recorded, not planned): if no edit endpoint serves,
  the cutout-assembly architecture survives as gen-only (final paper
  is decoupled from component paper by construction), losing the
  reference-conditioned head — escalation path = native ComfyUI
  workflow (object_info-driven) if the owner concurs.

### Pilot run 1 — canonical composite (2026-10-07, head/hero qwen-image, wing u1)

Timings on the hot model: head 59.7s, hero 127.0s, assembly seconds
(total 3.2 min) — versus u1's 8-15 min 50-step passes.

MACHINE (analyze_pilot_run1.py, deterministic + one Qwen3.8 probe):
- hero-only ghost intrusion: <3% both zones (THRESHOLD BLIND SPOT —
  big zones + thin features: the branch visibly traverses zone 1 and
  the tail grazes its top while scoring sub-threshold. Metric
  refinement owed: sub-zone grid sampling.)
- dash-survival in the 28px ghost-rim band: 15,582 / 224,235 px
  (6.95%) deviant from master S — qwen-image REPRODUCED the dashed
  guidelines (u1 shredded them); the 3px-dilated un-draw
  under-shot (5,876 px repaired). Two independent machines flag it
  (band metric + artifact_probe "dashed rectangular grid", conf 0.92).
- hero-pass drift vs S: changed_frac 0.9964, mean_over_changed
  18.78, p95 108 — GLOBAL RE-RENDER regime (u1 leaf-edit was
  localized whisper). Consequence is benign BY DESIGN: the cutout
  discards the model's paper; substrate ownership is exactly why the
  re-render is invisible on the plate.
- head treatment: ground_flat FAIL sigma 20.06 (flat contract not
  honoured — textured cream; benign post-cutout, gate adjusted for
  qwen-fed studies), border PASS; wing (u1) ground sigma 2.5 PASS.
- artifact_probe on the finished artwork: NO spurious text
  (conf 0.97), one flagged artifact = the dash grid.

EYE (adjudicated 2026-10-07):
- Substrate ownership READS as one continuous page; seams not
  salient at plate scale. Architectural question trending YES.
- Hero: excellent downy (covert spotting, scallops, stout short
  bill, upright on the branch); scale is smaller than wave-5 hero-b,
  generous negative space (helps the future text river).
- DEFECT (hero): crimson patch landed ANTERIOR (forecrown) — wrong
  for male (nape). Wave-5 hero-b disease, third appearance.
- DEFECT (hero): branch descends THROUGH the head ghost zone to the
  bottom edge; tail grazes the head zone top — keep-out obedience is
  weaker on this backend despite the explicit clause.
- HEAD treatment: bill pulled decisively toward correct by reference
  conditioning (A/B thesis confirmed qualitatively; still a touch
  narrow/spindly); scene CONTAMINATION — trunk + talons copied from
  the body reference (composition breach); register is scratchy
  pencil, not wash.
- THREE REGISTER problem: graphic-ink wing / soft-realistic hero /
  scratchy-pencil head — cohesion question goes to the owner.

FIX PLAN (queued): (1) local re-assembly, ZERO model spend —
selective dash-tone un-draw (band, low-sat, 150<=lum<=210, S-is-
paper) + deterministic hero keep-out FADE (alpha tapered to 0 at the
ghost rims, studies cover the inner boxes); (2) correction wave (model
spend) — hero: nape-position clause + branch terminal; head: trunk
purge clause, bill stoutness, wash register; (3) gap suite: replay
the two standardized drift stimuli on qwen-image beside the u1
envelopes; (4) full gate.

## 2026-10-07, late shift — att5, dash eradication, keep-out carrier probes

att4 (corrected, 2-ref): REGRESSED — whole bird on a trunk with talon
clusters; bill still long. Quarantined as
`pilot-head-female-att4-wholebird-regressed.png`. The whole-body
reference is named contaminant (it supplied the trunk + talons in
att3 AND att4; model attention followed the larger semantic anchor).

att5 (single-ref, imperative front-loaded): composition FIXED —
head only, no trunk/feet; flat contract finally honoured (ground
sigma 0.611 vs 20.06 run-1, border clean); bill still ~1.3 eye
diameters (qwen bias persists, flagged to owner). Banked as
`pilot-head-female.png`.

Dash eradication campaign (against the run-1 hero artefact): v1
tone-erase undershot (sat<28 guard sat exactly on the guide colour's
own saturation 28); v2 hero-alpha re-seat exposed SELF-DEFEAT — the
model redrew the guides INTO the hero output, the cutout ramp granted
them full alpha, and the re-seat re-added the grid just erased
(survival ROSE 4.9% -> 8.0%); v3 alpha-scrub (rim strips, dist
20-140, luma 100-225, sat<45) + relative-darkening base erase (no
absolute S-luma floor: the sl>=198 guard had skipped the vignetted
plate-edge strips). End state: nominal lines 98-99.5% clean by dense
scan (zone0-top 54px, zone1-top 200px faint speckle, sides ~0); the
survival metric's residual is hero-feather-fringe-dominated;
artifact_probe still flags "dashed grid" at 0.92. Superseded by the
owner pivot below before convergence.

KEEP-OUT CARRIER PROBES (512^2 S crop, qwen-image; artifacts
`qwenpm-*`, `qwen-alpha-mask-probe.json`; scripts `probe_alpha_mask.py`
+ `test_hardmask.py`; masks served at http://192.168.6.102:8765 —
host fetch proven via SSH from the inference box):

| Carrier | Verdict |
| --- | --- |
| Alpha hole in the input canvas (owner proposal) | DEAD — flattened to opaque in transit (output hole transparent-frac 0.0 under "change nothing"), and the model paints squarely INTO the hole when told to draw (centre_ink 308, p1b) |
| `mask` multipart FILE field | Accepted (no 400) — but the bridge does not 400 unknown fields, so acceptance is vacuous; superseded |
| `mask_url` form field (white=change / black=untouched per Qwen-Image-2.1 docs) | Plumbing ALIVE (host fetches the laptop-served URL) but mechanically INERT: all-black mask + "giant circle" prompt rewrote 39.1% of the canvas (white-mask twin: 30.5%; centre_ink 25600/25600 = the 160^2 box fully inked in BOTH). Centre-protected dot test: 126 centre ink px vs 286 in the free control — dot-size jitter, both dots plainly centred (images `qwenpm-p3*`). At best a weak soft cue; no guarantee |

Carrier ruling: qwen-image on this stack offers NO hard keep-out
channel. Pipeline contract (supersedes FIX PLAN (1)): (a) dashes die
at the source — hero input is the CLEAN sheet, no guide ink anywhere
(whole un-draw/erase/scrub stack demotes to defensive dead code);
(b) a verbal reservation clause in the hero prompt (soft); (c)
deterministic feathered alpha-FADE of the hero cutout at the keep-out
rims in assembly (hard, model-independent). Owner GO owed on the hero
re-pay under the new contract; banked hero quarantines as fallback
first.

Wave-6.1 result (2026-10-07, post-adapter-update): the hard mask is
ACCEPTED on the production shape (`mask_url` data-URL, `size` omitted,
native 1760x2368 canvas). Hero re-rolled `edit(clean-S+hard-mask+2refs)`,
112.6 s; run-1 hero quarantined as `pilot-hero-run1-dashes.png` (instant
fallback). Assembly read: alpha-scrub found 559 px (noise-class),
un-draw + tone-erase found 0 — there is no guide redraw left to chase.
Verification: band deviation EXCLUDING hero content = **0 px** (was 7,289);
artifact_probe verdict **CLEAN** (no dash-grid flag, no spurious text,
conf 0.95); head/wing ground+border all green; hero-only intrusion none.
The dash problem class is ELIMINATED AT THE SOURCE; the un-draw/erase/
scrub stack is retired defence-in-depth (kept, not exercised).
Delta vs run-1 hero (for the owner's eye): branch is now DIAGONAL and
terminates above the reserved areas (clause obeyed); lower-left opens
up; this roll's red patch reads NAPÉ-position (male-correct); the bill
reads shorter. Owed: owner visual adjudication, then the text stage
(settled four-piece design) and the real `run_review_local` gate.

## 2026-10-07, wing saga (wave-6.2) — species-defect adjudication + A/B

Owner adjudicated the banked u1 wing: a solid pale leading-edge panel
(plus buff tips) the species does not have; supplied an in-flight
photo as ground truth (intaked DEV-CLASS:
references/full/web-downy-wingflight-dev.jpg; manifest + harvest
note). Root cause: the frozen WING_BODY grammar DEMANDED the panel
("a broad pale grey-white panel of lesser coverts and scapulars at
the leading edge") — authored 2026-10-06 20:23 (d07d360, phase-2
drafting; a passerine-plate habit conflated with downy fact). u1
softened the sentence in rendering; qwen draws it literally. The
grammar is the journal of record: fixed AT the grammar level
(WING_W6_BODY) + new detector probe_wing_pattern.py (solid_panel /
buff_tips / spot_gradient / wing-only).

Wing roll ledger (qwen-image, 1200x900 on the S crop):
- roll-2: paid ACCIDENTALLY on the old spec (patch script asserted
  and aborted, but the launch chain fired — operator error; strict
  &&-discipline since). Archived pilot-wing-roll2-oldspec-qwen.png;
  datum: the old grammar reproduces the panel under qwen, as
  predicted.
- roll-3: fixed grammar + owner photo (single ref) — pattern FIXED
  (panel/buff absent) but the model copied the reference's whole
  in-flight SCENE (composition breach of the wing-alone clause).
  Archived pilot-wing-roll3-scene-copy-qwen.png; datum: single-ref
  over-anchoring when the subject imperative sits mid-grammar.
- roll-4: + WING_LEAD (wing-alone imperative front-loaded, the head
  lesson) — ALL GREEN (wing-only, no panel, no buff, gradient ok).
  ACTIVE plate wing (pilot-wing.png).
- A/B CONTROL (wing_noref.py — gen-only arm, corrected grammar, NO
  reference): ALSO ALL GREEN. FINDING: the corrected text alone
  carries the wing pattern — unlike the head's bill, which prompt
  space could NOT carry (A/B, att1/att2 long bills). Rule of thumb
  for the gap ledger: text carries QUALITATIVE ARRANGEMENTS (spot
  distribution, absence of panels, subject scope) but not
  QUANTITATIVE MORPHOMETRY (proportional ratios); the photograph
  remains the primary carrier of fine proportions.

Owed: owner picks the plate wing (ref-cond roll-4, active, vs
gen-only pilot-wing-noref.png), then the text stage.
Boarding decision (2026-10-07): the owner BOARDS THE GEN-ONLY wing
(architecture point: the specimen that proves the corrected grammar
carries the pattern unassisted). Ref-cond roll-4 banked as
pilot-wing-roll4-refcond-qwen.png; active asset =
pilot-wing-noref.png content at pilot-wing.png. Re-assembly local,
all gates green (wing ground/border pass, probe clean, band residue
excl. hero = 0). PLATE ART COMPLETE pending the text stage.

## 2026-10-07, wave-6.2 text stage — built, verified, green (commit dafbe83)

Ratified four-piece design implemented in the shared plate/ package
(feature-flagged so the wave-5 static path stays byte-stable for the
goldens):

1. Alpha-seeded river — layout.River unions the hero's EXACT cutout
   alpha with the luminance threshold (qwen washed mid-tones defeat the
   <150 test; the cutout ramp does not). Studies' boxes still occupy as
   rects.
2. Measured-capacity budgets — flow mode now builds the river FIRST and
   drives fit/prepare from corridor_capacity() (10th pct of free-run
   widths down the span) instead of the static box width (the wave-5
   blow-up root).
3. Overflow raises — FlowWriter.emit no longer draws blindly after 60
   failed placement hops; it RAISES (corridor exhausted at y / no free
   run wide enough). Silence was the failure mode.
4. Feathered paper backing under every text line + the title band
   (owner step 8) — title backing is what carries legibility over the
   hero branch reaching the top edge.

Pilot result (10s local, zero model spend, ZERO reword calls — the
content fit the capacity-fit budget as written): title centred over the
branch (backed, legible), Behaviour rivers around the head beak and the
tail, left column in the branch-free gutter, dual zero-based scale,
stamps. Gates: probe clean, dash residue excl. hero 0, wing gate pass,
hero-only intrusion none.

Gate-contract honesty log: the first two textured-plate probe runs
FLAGGED — first on mere text PRESENCE (calibration predates the text
stage), then on the body-length SCALE (perfectly straight rules read as
model weirdness under the raw-asset contract). Both were stale
expectations, not image tampering: artifact_probe gained expect_text +
a SYSTEM_TEXTURED whitelist (illustration/script-type/software-chrome
are provenance classes; only FOREIGN marks flag — frames not ours,
watermarks, halos, dash residue inside figures, non-script lettering).
Third run: clean, artifacts [].

## 2026-10-08, retrieval track folded into main (merge 0ea66cf; branch eval/retrieval @ a897722)

Forked session improved the textual-information / example-retrieval line
(owner steer: species text must come from retrieved, cited material).
Folded --no-ff as a pure-additive overlay (18 new files, +4006, zero
overlap with the wave-6.2 file sets); main worktree clean before and
after. Track ledger: station/eval/RETRIEVAL.md.

Shipped:
- Research generation via the owner's Open WebUI 0.11.4 endpoint
  (192.168.3.96:3000, SearXNG-backed web_search; OWUI_API_TOKEN from
  secrets.env), Qwen3.8 driving the agentic loop. Post-Camoufox fetch
  graft (cloudflare-pass + load-wait + section-expand), the loop is
  proven on the hardest case: the JS-rendered IUCN SPA (iucn-ab run:
  dead-URL recovery -> assessment id from Wikipedia -> rendered official
  page -> Least Concern, assessed 12 Jun 2025, matching the iNat taxon
  record independently).
- `owui_research.py` runner: seed -> kick -> poll the LEGACY
  /api/tasks/chat/{id} -> harvest by position (OWUI re-keys message
  ids); tag-keyed immutable artifacts per run (request/messages/content/
  digest).
- `claim_binder.py`: verbatim claim quotes must be CONTAINED in the
  bytes the run persisted; no model on the verification side. Evidence
  schema settled from the happy path: sources[] chips are ~503-char
  PREVIEWS; the authoritative evidence is the assistant `output`
  transcript (function_call <-> function_call_output linked by
  call_id) holding FULL rendered page text (12-13 kB fetches
  measured). First binding: 7/7 strict FOUND.
- Corpus verdict (wing-claims-1 run): the wave-2 authored
  pale-leading-edge-panel sentence is CONTRADICTED by all three sources
  (Wikipedia / AAB / Audubon — exhaustive descriptions list only
  discrete wing marks; model's epistemic caveat preserved). Bonus
  palette input: western populations darker, less wing white.
  Provenance classes settled: SOURCE:<url> (binder-verified) /
  OWNER-OBS:<asset> / STYLE: — untagged factual sentences fail the
  gate.

Convergence with the plate line: the owner-adjudicated wing pattern fix
at grammar level (61c9328) and the gen-only wing board (1499b95)
resolved the same defect from the lineage side; wing-claims-1 + binder
supply the evidence-side corroboration and become the standing
reference + gate for species text feeding grammars. Outstandings
(tracked in RETRIEVAL.md): URL post-pass fused with the binder into one
gate stage; profile_prompt run under the gate, re-baselined against
profile-low.json; example-retrieval role x sex x view matrix from the
iNat pool.

## 2026-10-08, wave-6.3 — layout refinements + resolution forensics

Owner directives after Pass-B sign-off (new hero ADOPTED, two layout
changes, plus a defect report at 100% zoom):

1. Wing box STRETCHED to the subject's landscape shape, head slid over
   (owner: "that is fine"): WING_BOX 556x483 -> 904x483 (wing coverage
   56% -> ~91%), HEAD_BOX (0.356-0.672W) -> (0.557-0.821W), right edge
   stopped short of STAMP_ZONE (0.835W). Head trades ~16% linear size,
   fills ~91% (was 92%). Stamps untouched.
2. Keep-out mask for hero generation now uses the studies' ACTUAL
   SILHOUETTES (plate/imaging.study_keepout_mask: same
   segment/tight-crop/contain placement as paste_study + 24px dilate)
   plus the title band — not bounding boxes. Strictly less imposed
   space. Live on the NEXT hero roll (mask is a generation-time input;
   current roll unaffected).
3. INTERPOLATION FIX (zero-cost): assembly now cuts the figure on the
   RECEIVED raster (ramp thresholds are scale-invariant luma distances;
   grow/feather track scale so plate-scale edge behaviour is unchanged)
   and does ONE LANCZOS resize of the RGBA. Old chain: default bicubic
   RGB 2x upscale first, cut after — double interpolation.

Resolution forensics (probe_bucket.py): the hero raster arrives at
896x1184 — the adapter's bucket is ASPECT-SELECTED FROM A FIXED SET
(~1.06MP; a 264x355 canvas STILL returned 896x1184, so bucket choice
ignores canvas scale). The plate is therefore a 2x bicubic UPSCALE of
the figure while the studies (1184px) are 2x DOWNSCALES — explaining
the owner's "hashed/pixelated at 100%" report (diffusion block noise
amplified by the upsample; the studies' sharpness is their downscale).
The LANCZOS fix removes the upsample RINGING but cannot remove in-source
noise. Supersampling the figure is ADAPTER-SIDE: the bridge needs a
bucket >= plate size at aspect ~0.743 (e.g. 1344x1808, 1536x2064, or
1760x2368 exact; the pre-update era DID return 1504x2048 on this
aspect, so the capability existed). Owed: owner's bridge table, then
one hero re-roll under the silhouette mask at the larger bucket.

## 2026-10-08 (cont.), resolution forensics closed by owner bridge debug

Owner traced the 896x1184 default: size must arrive as exact
"WIDTHxHEIGHT" (spaces tolerated); malformed values ("x" glyph, "auto")
were SILENTLY IGNORED -> default 896x1184. Fix inbound: return 400.
Furthermore Qwen rounds requested dims DOWN to multiples of 32 and caps
the long edge at 2048 without telling the caller. Law check against
evidence: 1200x900 -> 1184x896 and 1200x1200 -> 1184x1184 match the
observed study rasters exactly; the pre-update-era 1504x2048 hero =
Qwen's round-down of the true plate ask 1760x2368 (2368 -> 2048 cap,
1760 -> 1522 -> 1504). MAX hero raster = 1504x2048 (3.08 MP, 2.9x the
current pixel count; the plate then remains a gentle 1.17x LANCZOS
upscale - the same regime as the studies' downscale, which is why the
studies read sharp).

Bridge changes owed: (a) malformed size -> 400 [owner, in flight];
(b) mask path must ACCEPT a valid size, validate it 1:1 with image 1,
and forward it to Qwen (today: size+mask = 400; the size omission the
mask contract imposes is what leaves the hero at the 896x1184
default). Armed next step (wave-6.4): one hero re-roll at
size=1504x2048 under the silhouette + title keep-out (its first
exercise), cut-on-native, LANCZOS to plate, zoom A/B vs Pass-B.

## 2026-10-08 (rev.), resolution law REVISED by owner deep-read

"2048" is Qwen-Image-2.1's TOTAL PIXEL BUDGET (~4.2 MP), NOT a long-
edge cap. Check: 1760x2368 = 4.17 MP (fits), both dims multiples of
32 (1760 = 55x32, 2368 = 74x32) - the PLATE SIZE ITSELF is a
legitimate request. (Under the old reading, 1504x2048 = 3.08 MP was
conservative-but-valid; the pre-update era's 1504x2048 return then
reflects THAT ERA'S explicit size, not a cap.) Consequence: the armed
wave-6.4 re-roll targets size="1760x2368" - the hero raster ARRIVES
PLATE-NATIVE, the cut runs on it directly at the classic grow/feather
5/5 (the pipeline already no-ops the resize when raster == plate),
and the interpolation/resolution thread dissolves: model output =
plate pixels. Prerequisites unchanged: bridge (a) malformed size ->
400; (b) mask path forwards a valid 1:1 size (validate against image
1, fail loud). Side benefit for future species: the same budget
admits ~4MP study renders (studies currently request ~1.1-1.4 MP and
downscale happily into their boxes - no defect, no action).

## 2026-10-08, post-adapter-update preflight (hero re-roll STILL BLOCKED)

Owner's bridge update shipped; preflight (probe_adapter2.py + probe3,
mini canvases, ~6 small payments, zero hero-scale waste):

Backend confirmed ComfyUI w/ QwenImage21 nodes (surfaced via a
transient TextEncodeQwenImage21 crash on the first probe3 — one
watch-item for the owner's side).

Findings:
1. size + mask -> clean rejection now: "`size` cannot be combined
   with a mask: the canvas follows image 1". Good (old: ambiguous
   400). But the promised consequence does not hold: image-1 dims are
   IGNORED — canvas 544x704 (legal, in budget) -> 896x1152 back; the
   old probe (264x355 -> 896x1184) stands. The mask path normalises to
   a ~1.06MP aspect-bucket family no matter what the canvas measures.
2. Malformed size ("auto", no mask) on the EDIT path STILL silently
   rendered (896x1152) — the 400 fix is not live there.
3. OUR BUG (fixed): exp_substrate.call()'s except-handler clobbered
   `body` with the error text, so transports 2/3 resent an EMPTY
   payload (guaranteed waste) and the print swallowed e.args. Now:
   orig_body preserved across attempts, e.args printed loud. Every
   earlier "3-retry" window was really one real attempt.

THE OWED FIX (one, on their side): on the mask/edit path, render size
= the uploaded image-1 dims, clamped to the ~4.2MP pixel budget and
rounded DOWN to mult-of-32 — decoupled from the resolution knob that
encodes references (the OOM sink, keep refs ~1MP as agreed). With
canvas 1760x2368 (4.17MP, dims already mult-of-32) the hero must come
back 1760x2368: plate-native, cut on it directly, zero resize.
Secondary: malformed size -> 400 on the edit path.
Hero re-roll (silhouette+title keep-out, Pass-B fallback banked)
ARMED and one ping away.

## 2026-10-08/09, bridge fixed - preflight green, hero re-roll in flight

Owner's second bridge pass delivered the core fix (probe3 CONFIRMS):
the mask/edit path now HONORS IMAGE-1 DIMENSIONS within the pixel
budget - canvas 544x704 (legal dims, in budget) came back 544x704
(before: 896x1152). Owner ruling on the remaining probe finding:
"auto" as a size is an INTENTIONAL OpenAI-compat sentinel (ignored,
not an error) - the 400 expectation for "auto" is withdrawn; garbage
values (multiplication glyph etc.) still owe a 400.

Ref-name incident: the first relaunch crashed on FileNotFoundError -
the hero's reference string in the runner carried a typo ("downy");
the harvested file has ALWAYS been "wiki-downey-male-a.jpg"
(manifest: "File:Downey Woodpecker (male) a.jpg", CC BY-SA 2.0,
2519x2519, sha256 ae6d2ae9... VERIFIED against the disk file). Code
now uses the manifest-canonical name; the conditioning source is
unchanged (male, crimson nape, barred wing, on-trunk - visually
verified against the roll's intent).

Ops incident: the foreground 30-min shell timeout CLIPPED the first
full-canvas render (the 4.17MP hero is ~11x the 0.38MP probe's pixel
count and needs the runway) - one bounded payment lost (client killed
mid-response), no partial write, relaunched in the BACKGROUND (no
timeout ceiling). Standing reminder: keep the machine awake through
the payment window.

## 2026-10-09, hero lands PLATE-NATIVE; flow capacity fit promoted to dry-run simulation (wave-6.4)

Bridge fix CONFIRMED end-to-end: the mask/edit path now honors image-1
dims under the ~4.2MP budget (probe3: 544x704 -> 544x704). Full-canvas
hero re-roll paid ONCE (820.5s) and returned **(1760, 2368) raster =
plate-native**: cutout k=1.0 (grow/feather 5/5, no resize), 0px dash
scrub, mask respected. The interpolation thread is CLOSED — model
output IS plate pixels. The old 896-class Pass-B hero remains archived
(pilot-hero-passB-896.png) as the one-move fallback; Pass-A likewise.

First assembly with the native hero tripped the OLD 10th-percentile
corridor budget in the text stage (Overflow, zero-payment, local):
the new composition puts the branch web across the corridor mouth
(left-col free-runs p10 = 110px vs median 513px; worst rows y~380-580)
and the behavior zone across the bird's head/body (median run ~120px,
~28 lead-lines physically available at min pen, ~33 needed as-written).
Diagnosis: the 10th-pct width budget prices EVERY line at the tightest
pinch and cannot see the flow's per-line adaptivity — it false-alarm
Overflows (and pins the pen to the floor) when the hero crowds the
corridor mouth. A scratch dry-run of the REAL flow (same
place()/avail() arithmetic as emit) showed the as-written copy FITS:
left column @0.76 (9px — thinner than a certified margin) and
behavior nowhere above 0.72, where it clears by 29px.

Wave-6.4 (ratified architecture, all local/deterministic): the FLOW
path is now ARBITRATED BY THE DRY-RUN SIMULATION (plate/compose
_flow_fit + _sim_flow; text_panels FlowWriter trace; layout
corridor_samples):
  * pen selection = largest scale (0.04 steps, 0.72 floor) whose sim
    clears the zone floor with a 12px certified margin;
  * sim failure at the floor pen -> ESCALATING REWORD SALVAGE (max 2
    rounds, longest unit first, numbers-verbatim/no-ellipsis/0.4x-floor
    guarantees, cached + journaled, D-022);
  * reword candidates are validated BY THE SAME SIM (reword.fit_text
    embed oracle) — static (width, lines) math is not a valid
    feasibility predicate in a heterogeneous corridor (observed: a
    "31-line-fitting" draft that physically did not flow);
  * reword cache keys are SALTed with the river fingerprint (a
    sim-certified rewrite is hero-specific, never portable across
    heroes); salvage prompt is steered by a SIM-CALIBRATED hard
    character budget (word-prefix probes through the same oracle) —
    the model demonstrably cannot self-measure rendered lines
    (190-char drafts against a ~150-char corridor), and the physical
    line count of the box caps the prompt budget (phys_lines);
  * Overflow now carries evidence (cursor vs floor, deficit, rounds,
    sections reworded); the static path is untouched (fit_pen/prepare
    at box width — wave-5 goldens stay meaningful).

Reword infrastructure incidents, journaled as found:
  * reword MAX_TOKENS 1000 -> 8000: Qwen3.8's 'low' thinking tail ate
    the old cap (measured 817 reasoning + 61 content on the plain
    prompt; 3000/3000 finish=length, EMPTY content, on the harder
    sim-steered prompt). Empty replies now raise a SELF-DESCRIBING
    error carrying finish_reason + token accounting.
  * reword prompt: the line target became a HARD COUNTED CHARACTER
    LIMIT (rule 5) — analytic estimates understeered the model.

Outcome (artifacts/pilot-plate-artwork.png, sha f7c74be4...):
  * left column: scale 0.72, margin 34px, AS-WRITTEN (no reword)
  * behavior: scale 0.72, margin 47px, SALVAGED by one reword
    (1 model attempt, 60s, cache b8120604d3fa): 189 -> 114 chars
    (0.60x, no numeric tokens at stake); "dead or living trees"
    specificity conceded to the corridor. Audit file
    pilot-plate-artwork.reword.json written (D-022). NOTE FOR OWNER:
    the behavior wrap is visibly choppy in this roll because the bird
    sits mid-zone; the condensed copy is the capacity-fit consequence
    — flagged for your ruling (accept / prefer a reroll that keeps the
    right-center clearer).
  * gates: artifact_probe CLEAN (text conf 0.97, zero structural
    artifacts), hero-only intrusion none, dash survival 0.26% excl.
    hero (noise-tier), studies ground/border all pass.
  * DOUBLE-RUN BYTE-IDENTITY: re-run sha1 f7c74be4... == f7c74be4...
    (sim scan + cached reword are deterministic).
  * 100%-zoom chest A/B (same plate-region box, 4x nearest): Pass-B
    shows the upsampled mush (the "hash"); Pass-C resolves individual
    feathers and crisp wing-bars. Different poses (fresh roll), same
    plate coordinates — the texture contrast is the point.

Ops notes: one bounded payment lost to my own 30-min foreground
timeout on the first full-canvas attempt (server-side render moot, no
partial write); re-launched in background, no ceiling. Hero reference
typo fixed to the manifest-canonical wiki-downey-male-a.jpg
(sha-verified) before launch.

Next: owner verdict on the plate (look + behavior-condensation ruling),
then run_review_local.py (production seam reviewer) on this plate,
golden re-record (tests still encode wave-5.4f/pre-6.3 geometry),
phase-3 promotion, gap-quantification suite.

## 2026-10-09, wave-6.5 — vision-model-guided text-zone layout (owner pivot; sealed pending look verdict)

Context: owner reported (a) a visible line-lead defect — at 100% zoom the
bottom of every text line "fades out" — and (b) requested the hero-gen
prompt for review. The defect triage and the ensuing lead correction
surfaced two deeper river/backing bugs; meanwhile the layout question
(the wave-6.4 "choppy behavior / column crowd" flag) became a hard
owner ruling instead of a tuning item.

OWNER RULINGS (override my recommendations; 2026-10-09):
  1. PURE OPEN proposal stance — no canon anchor; the model picks
     wherever it judges best each roll.
  2. STACKING allowed — one box may hold multiple segments (stack in
     grammar order: measurements, habitat, field_marks, behavior).
  3. On 3-round exhaustion, RAISE Overflow — NO fallback to the fixed
     layout. The vision pass is a HARD DEPENDENCY of the plate.

DEFECT 1 — line lead below full line height (owner-visible fade).
  Root cause: STYLES leads (50/47/45) were TUNED BELOW each face's
  measured full line height (Caveat asc+desc = 62px @48pt; Kalam 65@40;
  Serif 45@40). Every line's descenders reached into the next line's
  territory, and the wave-6 paper backing (rect starting 6px ABOVE each
  new line, sigma-6 blur) then washed out the line above's descenders —
  the "faded bottom of each line, last line intact" signature.
  Fix (metric-derived, guarded by tests/test_style_leads.py):
  caveat 50->65 (val->val 62, head52-desc->val 63, +2 buffer),
  kalam 47->68, serif 45->48. SECOND ORDER: backing top overhang 6px ->
  2px (text_panels.FlowWriter._back) so the scrape can never reach up
  into the line above's descender zone (buffer >= 3*scale px >= 2.16px
  at min scale 0.72). Verified 100%/3x: descender tails crisp, no fade.
  Ripple: the fixed left column (1492px span) is now UNDER-capacious
  for this profile's as-written content at >= 0.72 pen (needs ~1872px
  at 0.72) — the lead fix bought real typography at the price of the
  old box. That price is exactly what the vision pass exists to pay:
  bigger/taller/differently-placed boxes where the paper allows.

DEFECT 2 — river mask "wash fog" (discovered chasing vision cert
failures; the bigger fish).
  Symptoms: proposed boxes on VISUALLY SPOTLESS paper failed the dry-run
  sim; the canonical column itself could not place a ~370px line
  ANYWHERE in its top two thirds (placements only succeeded at y>1600).
  Forensics: the sealed-era reword salt (river-mask sha f836ff4c8e12,
  from the 01:11-01:26 rehearsal caches) is NOT reproducible from
  current artifacts (today's full-fidelity mask = 424a18ffa914) — the
  sealed river differed from the current one on byte-identical inputs;
  and the sealed plate itself shows the fog's fingerprint: column text
  shoved into the bottom two thirds, the top-left quadrant blank,
  behavior wrap choppy (the very look that triggered this pivot).
  Cause: River unions the hero cutout alpha with lum<150 at threshold
  >8. The native hero REPAINTS the paper: its mottle tail rides the
  cutout ramp, so ~9-11% of the sheet (100% of the fogged left-column
  pixels measured to sit on BRIGHT paper, lum>195 — pure wash, not
  ink) earned occupancy. Dilated, each such pixel poisons an 18px
  corridor column; at that density the free-run landscape fragments
  until no readable line fits.
  Fix (plate/layout.py River.__init__):
    * solid-figure union only: alpha > 160 (measured: plate fraction
      ~5.8%, tightly the figure footprint; solid figure rides the
      ramp >= 160, faint wash does not). Washed mid-tones (the
      original motivation) still register via the solid-alpha rim.
    * morphological opening (2x MinFilter-3 erosion) before the
      MaxFilter dilation: kills paper-mottle specks <= ~5px that the
      <150 test keeps on a scanned sheet; strokes/branches/wash fields
      survive (dilate restores, net outward gain). Filters commute
      with the lighter()-union, so union-then-open is pixel-identical
      to per-source morphology.
  Verification: left column free-run 644px (full width) top to bottom;
  hero center still blocked (132px pocket — bright-plumage residual,
  see below); column as-written certifies at 0.80 (192px margin) and
  0.72 (322px); behavior as-written certifies 0.72-0.80.
  RESIDUAL (watch item): bright plumage (white underparts: lum bright,
  alpha ramp < 160) is river-free — text COULD theoretically route onto
  white breast patches. Backstops: vision prompt warns against
  solid-ink areas, reserved-chrome rects, and the QC artifact_probe on
  the finished plate. No incident observed on this roll.
  Consequence for the reword cache: river salt changed -> all
  rehearsal-era caches miss (designed behaviour; cache hits re-validate
  against the current zone-sim). No action needed.

DESIGN (plate/vision_layout.py; propose/validate/certify):
  * PROPOSE: one locked-schema vision call on the pre-text composite
    (hero+studies+title+dual-scale+stamps; title/scale drawn on a copy).
    Pure-open per ruling 1; stacking per ruling 2.
  * VALIDATE (deterministic, measured errors): segment partition,
    bounds/page-margin, min sizes, mutual disjointness (2% kiss tol),
    ZERO overlap with reserved chrome (title band, dual scale+ruler,
    both studies, stamp grid), and the INK-DOMINANCE gate: box ink
    share (darkness>60) capped at 0.35 — calibrated on this canvas
    (clean column 0.00, grazing behavior box 0.23 proven carryable,
    hero mass 0.30-0.59). Rejections carry the measured share.
  * CERTIFY: per box, compose._flow_fit (dry-run sim on the real river,
    largest pen clearing the box floor; escalating reword salvage).
    The model cannot claim a box the corridor cannot carry.
  * Exhastion -> Overflow with the last measured evidence; NO fallback
    (ruling 3). Accepted proposals cached at
    artifacts/layout-cache/<sha256(canvas-256px-gray + segment set)>
    .json — cache hits re-validate + re-certify offline (double-run
    byte-identity; commit the cache as the golden fixture). Rounds
    journaled to artifacts/layout-log/ (D-022). Env hatch
    PLATE_LAYOUT_OFFLINE=1 refuses model calls (miss => raise).
  CRITIQUE-LOOP EVOLUTION (3 dead teachable failures -> 1 clean
  acceptance): (a) ink gate + per-box ink-share evidence taught the
  model away from hero-mass boxes to clean paper; (b) cert-fail
  evidence translated from sim internals to plate language (box coords,
  ink %, lines fit vs owed, REQUIRED height in plate-normalized units);
  (c) CONTENT BULK MEASURED, not impressed: drawer-exact line counts
  per segment at 600px (text_panels._block_lines, Pen@1.0 — species-
  neutral, recomputed per plate: meas 3 / habitat 7 / field_marks 18 /
  behavior 8) plus the ~600/W wrap rule. The model had sized
  field_marks at ~40% of required height on vibes; with measured
  counts it proposed a correct layout on ROUND 1 of the first
  post-fix run. Ops scar: vision max_tokens 4000 starved on 'low'
  thinking (3x finish='length', 0 content) — 8000 per wave-6.4.

RESULT (pilot, Downy Woodpecker, style caveat):
  * Layout ACCEPTED round 1 (model:1, 17.6s call), then cache-served:
    box0 [0.04,0.13-0.49,0.78] measurements+habitat+behavior stacked;
    box1 [0.50,0.14-0.80,0.78] field_marks alone (grazing the branch —
    lines route around the bird, on feathered paper).
  * Fit: box0 scale 1.0 margin 369px; box1 scale 0.8 margin 60px.
    AS-WRITTEN, zero reword (the sealed roll's behavior condensation
    is obsolete — 189-char original now fits; fixed-layout look/
    condensation ruling SUPERSEDED by this plate's look verdict).
  * Gates: artifact_probe CLEAN conf 0.98 (text present, zero
    structural artifacts), hero-only intrusion none (<3%), dash
    survival 0.26% excl. hero (noise-tier, identical to sealed),
    studies ground/border all pass.
  * DOUBLE-RUN BYTE-IDENTITY: sha b5b8bdf8f965d7cb == b5b8bdf8f965d7cb
    (second run: cache hit, 7s, fully offline-capable).
  * Old sealed plate preserved at git f870af6 (A/B reference).

Costs this session: 9 vision calls (17-35s each, small payload) +
3 small reword probes; zero image payments.

Next: OWNER LOOK VERDICT on the vision-layout plate (sits on the
table with 100% A/B crops). On green: run_review_local.py (production
seam reviewer), golden re-record (tests encode pre-6.5 geometry AND the
lead/mask semantics changed — expected churn), phase-3 promotion
(vision_layout + reword join the production composer; needs LLM
endpoint injection), gap-quantification suite.
