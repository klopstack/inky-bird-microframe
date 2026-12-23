# Reference harvest — procedure + Downy instance (2026-10-06)

> The photos themselves are not in this repository: several are
> all-rights-reserved or have no recorded licence. `manifest.json` and
> `manifest-full.json` list their sources.

Per D-024 this is a *procedure*; the Downy selection below is its first
instance. Future: automate as `ref_harvest.py` (vision-scored suitability via
the Qwen3.8 channel, JSON schema per element; degraded mode when unsuitable).

## Procedure (species-general)
1. **Seed** — any prior full-res refs on file for the taxon (keep; comparability).
2. **iNat crawl** — `GET /v1/observations?taxon_id=T&quality_grade=research`
   paginated (`per_page=100`); dedupe by observation; take first photo per obs
   with `original_dimensions` long edge ≥ 1600 px. License from obs
   `license_code` (photo-level license can be *stricter* — record both).
3. **Screen** — download `medium.jpg` (S3 public:
   `inaturalist-open-data.../photos/{photo_id}/medium.jpg`); contact-sheet.
   Screening only needs ~768 px.
4. **Commons fallback** (when the iNat pool lacks a needed element):
   `commons.wikimedia.org/w/api.php?action=query&generator=search` over the
   scientific + common name; require original ≥ ~1500 px on the short edge for
   detail elements (head/wing), any clean size for whole-body; record
   `LicenseShortName` + Artist from `extmetadata`.
4b. **Curated-registry sources** (owner-discovered elite ID/aging galleries —
   the class human search finds and bulk APIs miss). Registry =
   `references/sources.toml`: one entry per site (base_url_pattern, region,
   license_class, credits). Harvester expands the pattern for the taxon's page
   URL, enumerates `<img>`, screens + vision-scores like everything else.
   Discovery stays human (one line per gallery); processing is automatic.
   Entry #1: McGill Bird Observatory photo library
   (`migrationresearch.org/mbo/id/{code}.html`, © Migration Research
   Foundation, `all-rights-reserved-internal-ref`).
   Note: gallery pages are 20+ yr old; expect 404s on deep files — the
   enumerator must skip, not abort.
5. **Select per element** — element roles are fixed grammar slots (D-016 /
   plate grammar D): `hero` (whole body, ¾-front preferred, sharpest),
   `head` (bill-vs-head proportion, malar/collar lines, frontal or steep ¾),
   `wing` (folded-covert/flight-feather pattern, dorsal views count),
   `context` (behaviour/posture, optional). Pick ≥1 per element when
   available; **anti-mirror rule**: never pick a photo whose head is mirrored
   from the others for a *single* conditioned job (feeds the known u1 mirror
   artefact, OF-L4 lineage).
6. **Fetch + manifest** — `large.jpg` (or Commons original) into
   `references/full/`; `manifest-full.json` gains source/license/geography/
   dimensions/**role**. SHA-record at commit time.
7. **Degraded mode** — if any element stays empty after 2 iNat pages + Commons:
   proceed unconditioned for that element and note it in the ledger. Plates
   still ship (D-024).

Corpus licensing note: internal evaluation/display use only; the published
surface (if ever) must lean on the cc0/public-domain subset — flagged in the
manifest. cc-by-* requires attribution in the plate footer *if distributed*;
personal display: keep attributions in the manifest.

## Downy instance (taxon 792988)
Source pools:
- iNat seeds: obs 406251674 (8-photo burst, distant telephoto — habitat/posture
  + **white back stripe** frames only; cc-by-nc/nd), obs 406243925 (birch,
  **cc0** 2038² — pattern + posture, bill turned away), obs 406243037 (spyglass
  speck — rejected, insufficient).
- iNat crawl (research grade, ≥1600 px, p.1–3): 20 screens; usable:
  746454389 (silhouette profile on dead limb, sky background, bill clean —
  **strongest bill-length ref**), 746469002 (**cc0**, ¾-front, bill toward
  cam), 746478666 (feeder ¾-front, red nape), 746305682 (perched profile),
  746269030 (lying-down flank view, wing-edge barring), 746277867 (suet,
  nape), 746386557/other (rejected: distance/foliage obstruction).
- Commons (fallback, head/wing detail): downy01 1752² (CC BY-SA 3.0, clean ¾
  front on stump), burtonsville-profile 2742² (CC BY 2.0, lateral profile,
  bill proportion obvious), burtonsville-head 2227² (CC BY 2.0, sharp ¾-front
  head, thin malar), pd-male-front 674×900 (**public domain**, frontal head,
  smaller but clean), downey-male-a 2519² (CC BY-SA 2.0, climbing, coverts +
  barred primaries superb), in-PP 4064×2755 (ground pose, underparts —
  candidate `context`, not fetched to full yet).

Selected bundle (roles; full files in `references/full/`):

| role  | files                                              | why                                                                  |
|-------|----------------------------------------------------|----------------------------------------------------------------------|
| hero  | wiki-downy01, wiki-burtonsville-profile, 746454389 | ¾-front + 2 profiles; sky-silhouette nails bill/limb proportion      |
| head  | wiki-pd-male-front, wiki-burtonsville-head, 746469002 | frontal + sharp ¾ + cc0 ¾; all show bill ≲ head length |
| wing  | 406243925-746338004 (cc0 birch), 746269030, wiki-downey-male-a | back stripe, flank barring, covert spots |
| context | (reuse birch; in-PP optional)                    | posture repertoire                                                  |

Known gaps deliberately accepted: no *studio* wing-covert macro exists in CC
corpora at this depth — wing element relies on 3 complementary views + the
round-spots clause; revisit only if the conditioned wing study still misses.

Comparability note: the 75 px `dowwoo-ref*.jpg` review set and
`manifest.json` are **untouched** — earlier scorecards (t4–t11) remain valid.
`references/full/` + `manifest-full.json` serve the *conditioning grid* only,
until the review-side upgrade is separately ledgered.

## 2026-10-07 — dev-class female intake (wave-6 pilot)

Owner supplied two web photos (development-only scope; plate is not
for distribution — upstream already ships a downy plate):

- web-female-head-dev.jpg — 800x640, female head close-up near profile.
- web-female-body-dev.jpg — 2041x2858, whole bird on trunk, "Jason Lapre" watermark.

Class: DEV-CLASS, NON-REDISTRIBUTABLE, no license record. HARD
condition tracked: replace with provenanced assets before anything
touches the integration suite. Both read female (no red nape); the
body shot independently confirms downy features (short stout bill,
white-spotted greater coverts). Role split: head-closeup = PRIMARY
anatomy conditioner (face pattern, bill length), body = secondary
(proportions, posture). Original URL not captured — an example-gather
task (promotion prerequisite) would close that gap going forward.

2026-10-07 (late shift): wing-pattern reference
- web-downy-wingflight-dev.jpg — 1080x1350, downy in flight, both wings
  fully spread (dorsal + ventral visible). Owner-supplied
  (preview.redd.it link) the same evening he adjudicated the banked
  wing's solid pale leading-edge panel as a species anomaly. Same
  class as above: DEV-CLASS, NON-REDISTRIBUTABLE, no license record —
  replace with a provenanced asset before the integration suite. Role:
  PRIMARY pattern conditioner for the wing study. Anatomical read:
  white on the wing exists ONLY as discrete spots on dark feathers
  (bold on the coverts, finer and sparser toward the primaries; outer
  primaries dusky); the solid cream area visible near the tail is the
  undertail coverts — a vent body structure, out of scope for a
  wing-only study.
