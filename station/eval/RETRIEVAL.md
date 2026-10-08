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

Branch: `eval/retrieval` (off main @ 2e643b3). Gitignored inputs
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
  iucnredlist.org 404'd behind JS and ate the run budget.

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

## Queued

1. On Camoufox GO: rerun `research-iucn` (direct A/B), then
   `research-wing-claims`; inspect `sources`/`output` fields on a
   HAPPY-path message to finalize the evidence schema.
2. Citation post-pass: every cited URL re-resolved locally (allowlist +
   HTTP 200 + domain identity) — mechanical, no model.
3. Sentence-level claim binder: grammar sentences tagged `SOURCE:<url>` or
   `STYLE:`; unsourced factual sentences fail (the wing-defect gate).
4. Example retrieval: iNat observation search → role×sex×view matrix
   curation with license classes (REDISTRIB / INTERNAL / DEV), the
   `web-downy-wingflight-dev.jpg` cell included; vision auto-tagging of
   candidates (Qwen3.8) — AFTER the text line proves out.
