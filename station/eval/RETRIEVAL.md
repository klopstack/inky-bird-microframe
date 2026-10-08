# station/eval — retrieval track (fork of the wave-6 pilot, 2026-10-07/08)

Mission (owner): species descriptions feeding the plate grammars must come
from retrieved, cited sources (iNaturalist / Cornell eBird / Wikipedia and
the rest of the allowlist), and example retrieval must produce dependable
reference material. Motivating defect: the wave-2 wing grammar carried an
authored sentence ("a broad pale grey-white panel of lesser coverts and
scapulars at the leading edge", `run_phase2_gen.py` WING_BODY, commit
d07d360) that no source supports — the real downy's upperside wing is white
ONLY as discrete marks on dark feathers (owner reference photo, 2026-10-07
night, `references/full/web-downy-wingflight-dev.jpg`).

Branch: `eval/retrieval` (off main @ 2e643b3). FOLDED INTO MAIN
2026-10-08 as --no-ff merge 0ea66cf (pure-additive, zero overlap with
the wave-6.2 file sets); the worktree stays as this session's
workspace. Gitignored inputs
(`reference/`, `secrets.env`) are SYMLINKED from the main checkout — do
not commit through them.

## Seam finding (why the profile's "sources" are unverified)

Upstream `profile_prompt` (prompts.py L79-84) assumes a browsing generator;
upstream satisfies it via Codex CLI **with `--search`** (codex_runner.py
L153). The local adaptation (`run_profile_local.py`) feeds the SAME prompt
to a stateless Qwen3.8 chat completion — no tools, no network leg — so the
wave-1 profile's citations (profile-low.json) are parametric recall wearing
allowlisted URLs. `parse_species_profile` (codex_runner.py L368) validates
STRUCTURE only (counts, HTTPS, allowlist, domain independence), never that
a cited page contains any claim. The deficit fails silently and shifts
authority to whoever authors the missing prose (the wing defect).

## Owner-directed course change (2026-10-08)

No bespoke fetch/ground/verify stack: the **Open WebUI 0.11.4** instance on
the inference host (`http://192.168.3.96:3000`, container
`llm-stack-open-webui-1`, SearXNG-backed `web_search`, auth via
`OWUI_API_TOKEN` in this directory's secrets.env) runs the agentic loop
itself. Models exposed: Qwen3-14B-INT4, Qwen3.8, sensenova-infographic,
arena-model.

Contract pinned by `owui_research_probe.py` (artifact
`artifacts/owui-smoke-*`):
- `POST /api/v1/chats/new` seeds the conversation; **OWUI re-keys message
  ids on save** — harvest by position (last assistant message), never by
  seeded id.
- `POST /api/chat/completions` (stream=true, `session_id`,
  `features.web_search`) KICKS an async run; the stream returns in ~0.1s.
- Run state: **`GET /api/tasks/chat/{chat_id}`** (LEGACY path; the
  `/api/v1/tasks*` paths return the SPA HTML shell) → `{"task_ids":[…]}`,
  idle = empty list.
- Assistant message keys on a live run: `content, done, model, output,
  sources, parentId, role, …` — `sources` is the citation slot; the full
  message JSON is the evidence artifact (D-022).
- FINDING: Qwen3.8 drives the OWUI loop well (search → hypothesis → retry,
  narrated), but the STATIC fetch leg cannot read JS-rendered SPAs —
  iucnredlist.org 404'd behind JS and ate the run budget. FIXED 2026-10-08
  by the owner's Camoufox graft; the same task now passes (below).

Fetch-leg fix (owner, in flight 2026-10-08): firefox-based **Camoufox**
container with Cloudflare-pass + page-load-wait + collapsed-section-expand
logic, grafted onto OWUI's fetch path.

## Allowed-domains recon (2026-10-08, from the laptop)

| Domain | Route | Status |
| --- | --- | --- |
| wikipedia.org | `/w/index.php?action=raw` wikitext (policy UA) | OK — full "Downy woodpecker" article, 19.5k chars, real Description/Taxonomy/… sections. REST gateway 403s from this IP (raw wikitext is the route) |
| api.inaturalist.org | `/v1/taxa/792988` | OK — taxon record, NatureServe/IUCN statuses, 214,676 obs; **no description field** for this taxon (iNat = identity + examples, not text) |
| allaboutbirds.org | plain HTTP 403 (Anubis challenge page) | OWUI/SearXNG route TBD post-Camoufox; local `anubis_client.py` PoW solve currently 403s (protocol drift?) |
| audubon.org | species-account URL soft-404 (SPA) | parked; URL structure unstable |
| ebird.org | public species page = JS shell (4.9 kB) | parked; CLMB text via macaulaylibrary.org instead (also Anubis'd, 403 via local client) |
| nationalzoo.si.edu / .com | connection fail from this network | parked |
| birdsoftheworld.org | paywalled | excluded |

## Post-Camoufox results (2026-10-08)

Both staged stimuli fired through `owui_research.py` after the owner's
Camoufox graft (cloudflare-pass + load-wait + collapsed-section expand)
landed on OWUI's fetch path.

- `owui-runs/iucn-ab` (203 s, 52 transcript events) — the sad-path A/B,
  NOW GREEN. Guessed a dead species URL (the 404 page is preserved in
  the evidence), mined the assessment id T22681155/A141048303 from
  Wikipedia, opened the official RENDERED IUCN page (11.8 kB of full
  page text in the transcript), and answered **Least Concern, assessed
  12 Jun 2025, assessor BirdLife** — agreeing with the iNat taxon record
  pulled separately. The pre-fix run starved on exactly this SPA.
- `owui-runs/wing-claims-1` (197 s) — the mission task. All three
  sources genuinely fetched: Wikipedia 12.9 kB, AAB guide 6.9 kB,
  Audubon field guide 4.2 kB; the dead /bird-guide/ URL was reported
  honestly and replaced by search. Coverage stated plainly ("the
  entirety of the article's dorsal-wing description"). Solid-panel
  verdict: **CONTRADICTED x3, OVERALL CONTRADICTED**, with the correct
  epistemic caveat (no source negates the panel; the descriptions are
  exhaustive and list only discrete marks). Bonus for plates: western
  populations darker with less wing white (AAB), Rockies note
  (Audubon/Kaufman). The wave-2 pale-panel sentence is formally
  refuted by the corpus.

Evidence schema, settled from the happy path:
- `sources[].document` (source chips) = **~503-char per-source
  PREVIEW** (measured: every document exactly 503 chars).
  Chip-level corroboration only.
- The AUTHORITATIVE bytes = the assistant message's `output`
  transcript: `function_call {name, arguments{url|query}, call_id}`
  paired with `function_call_output {call_id, output[{text}]}`, with
  `reasoning`/`message` events interleaved. Holds the FULL rendered
  pages. The persisted messages.json (87–110 kB per run) IS the D-022
  artifact.

Claim-binding closed loop: `claim_binder.py` v2 re-checked all seven
verbatim quotes (6 wing + 1 iucn) against those bytes, no model
involved. Bound against the chip previews: 2/7 (proved the cap).
Bound against the transcript: **7/7 strict FOUND**, each quote
matching the exact URL it was attributed to. The wing-defect sentence
would have been caught at authoring time by exactly this gate.

Provenance classes (settled): every prose/grammar sentence carries
exactly ONE tag — `SOURCE:<url>` (binder-verified), `OWNER-OBS:<asset>`
(owner photo/field observation; e.g. the primaries/tips detail that
NONE of the three text sources addresses), or `STYLE:` (house voice).
Un-tagged factual sentences FAIL.

## Tooling

- `owui_research_probe.py` — the probe that pinned the contract above
  (burned one IUCN run; artifacts kept as the sad-path datum).
- `owui_research.py` — the runner (the track's `call_stage`): tag-keyed
  artifacts under `artifacts/owui-runs/<tag>/` {request, messages,
  content, digest}; polls tasks; never overwrites a tag in place.
- Stimuli: `artifacts/prompts/research-iucn.txt` (sad-path A/B vs the
  Camoufox fix) and `artifacts/prompts/research-wing-claims.txt` (the
  mission-shaped task: verbatim per-source quotes on upperside wing
  pattern incl. the solid-panel question).
- `claim_binder.py` — binds claim quotes (claims json) against run
  artifact bytes (output transcript primary, chip previews secondary);
  strict match, reported-only FUZZY casefold fallback, exit 1 on
  MISSING. Seed claims: `artifacts/owui-runs/claims-wing-v1.json`.
- `artifacts/owui-runs/<tag>/` — per-run artifacts {request, messages,
  content, digest}; tags are immutable. Live: `iucn-ab`,
  `wing-claims-1`.

## Queued

1. Mechanical citation post-pass over run prose: re-resolve every cited
   URL (HTTP 200 + host in allowlist + title sniff); fold with the
   binder into one `gate` stage.
2. Run the real `profile_prompt` through OWUI/Qwen3.8 under the gate;
   re-baseline against `profile-low.json` (recollection citations) —
   the concrete seam-closing demo. Scope question (profile first vs
   both prompt families) still open for the owner.
3. Grammar claim-binding as standing rule (the wing re-roll has LANDED
   on the lineage side: fix 61c9328, gen-only board 1499b95, text
   stage dafbe83 — the uncommitted premise is stale): every species-
   prose sentence in the plate grammars carries exactly one
   SOURCE:/OWNER-OBS:/STYLE: tag; `wing-claims-1` + the binder
   retro-corroborate the fix; primaries/tips sentences remain OWNER-OBS
   (owner's flight photo — no text source covers it).
4. Example retrieval: iNat observation search → role×sex×view matrix
   curation with license classes (REDISTRIB / INTERNAL / DEV), the
   `web-downy-wingflight-dev.jpg` cell included; vision auto-tagging of
   candidates (Qwen3.8) — AFTER the text line proves out.
