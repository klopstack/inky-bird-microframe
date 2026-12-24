"""LLM "reword to fit" — the owner-directed overflow escape (2026-10-06).

When a validated-profile section cannot fit its allotted lines even after
font auto-fit, the section is handed to the chat model (same sanctioned
recipe as profile generation: Qwen3.8 on the local stack,
reasoning_effort "low", response_format json_schema) and asked to REWORD
it shorter. Owner spec: "asking a language model to reword the section to
fit. no ellipsis."  Guarantees:

  * never mechanically trimmed; no ellipsis — drafts containing "..." or
    "…" are rejected;
  * every number / unit / figure token of the original must appear
    VERBATIM in the rewrite;
  * the rewrite must actually fit the line budget in the final font;
  * length bounded to [0.4, 1.0] × the original character count
    (no collapse, no expansion);
  * at most 2 model calls; the retry prompt carries the failed checks;
  * any persistent failure RAISES RewordError — a plate never ships with
    guessed or truncated text (same doctrine as chrome.scale_bounds:
    silence is a data error).

Reproducibility (golden double-run identity): an accepted rewrite is
cached at artifacts/reword-cache/<sha256>.json, keyed by
model|label|text|style|face|pt|width|lines; a validating cache hit skips
the model entirely, so renders stay byte-identical (and work offline).
Every model round-trip is journaled under artifacts/reword-log/
(D-022 audit trail: raw draft tail, verdict, errors per attempt).

Operator escape hatches (env):
  PLATE_REWORD_OFFLINE=1   refuse model calls; fit_text raises instead
                           (renders fail loudly rather than guess)
  IBF_EVAL_BASE_URL / IBF_EVAL_CHAT_MODEL / IBF_EVAL_TOKEN
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
import urllib.request
from pathlib import Path

CACHE_DIR = LOG_DIR = LAYOUT_CACHE_DIR = LAYOUT_LOG_DIR = Path()
BASE_URL = MODEL = AUTH = ""


def configure(base_url: str, model: str, token: str, store: Path) -> None:
    """Set the chat endpoint and where rewrites and layouts are cached and logged."""
    global BASE_URL, MODEL, AUTH, CACHE_DIR, LOG_DIR, LAYOUT_CACHE_DIR, LAYOUT_LOG_DIR
    BASE_URL, MODEL, AUTH = base_url, model, f"Bearer {token}"
    CACHE_DIR, LOG_DIR = store / "reword-cache", store / "reword-log"
    LAYOUT_CACHE_DIR, LAYOUT_LOG_DIR = store / "layout-cache", store / "layout-log"


# The eval scripts run from station/eval; the controller calls configure() itself.
configure(os.environ.get("IBF_EVAL_BASE_URL", "http://192.168.3.96:8080/v1"),
          os.environ.get("IBF_EVAL_CHAT_MODEL", "Qwen3.8"),
          os.environ.get("IBF_EVAL_TOKEN", "sk-noop"), Path("artifacts"))
TIMEOUT_S = 600
MAX_ATTEMPTS = 2
# Completion budget incl. THINKING: Qwen3.8 at reasoning_effort 'low'
# shows a fat thinking tail — 817 tok on the plain reword prompt, a full
# 3000 (finishing 'length', zero content) on the harder sim-steered
# salvage prompt (2026-10-09, journal-visible). 8000 leaves content real
# head-room without approaching the model context limit; the cost is a
# few extra seconds per attempt on the local stack.
MAX_TOKENS = 8000

SCHEMA = {
    "name": "section_reword",
    "schema": {
        "type": "object",
        "properties": {"text": {"type": "string"}},
        "required": ["text"],
        "additionalProperties": False,
    },
}

# Numbers with optional unit glued on: "5.5", "6 in", "34 g", "15 cm", "10%"
_NUM_RE = re.compile(r"\d+(?:[.,]\d+)*(?:\s?(?:in|inches?|cm|mm|oz|g|lb|kg|%))?\b")


class RewordError(RuntimeError):
    """A section cannot be safely reworded to fit (fail loud, no plate)."""


def fits(text: str, d, ft, max_w: float, max_lines: int) -> bool:
    """True iff text wraps to at most max_lines at max_w px, using the
    PANEL'S OWN wrapper so budget math agrees with rendering exactly."""
    from .fonts import wrap
    return len(wrap(d, text, ft, max_w)) <= max_lines


def _tokens(text: str) -> frozenset:
    return frozenset(_NUM_RE.findall(text))


def _target_chars(d, ft, max_w: float, max_lines: int) -> int:
    sample = "abcdefghij kl mn opqrst uvwx yz "
    cw = d.textlength(sample, font=ft) / max(1, len(sample))
    per_line = max(10, int(max_w / cw) - 3)  # ~3-char safety margin
    return max(per_line, 20) * max(1, max_lines)


def _validate(text: str | None, orig: str, d, ft, max_w: float,
              max_lines: int, embed=None) -> list[str]:
    if not isinstance(text, str) or not text.strip():
        return ["empty or non-string output"]
    errs: list[str] = []
    if "\u2026" in text or "..." in text:
        errs.append("contains an ellipsis (forbidden)")
    missing = _tokens(orig) - _tokens(text)
    if missing:
        errs.append(f"drops numeric/unit tokens: {sorted(missing)}")
    if embed is not None:
        # FLOW ZONE: the corridor is heterogeneous, so the only honest
        # line-budget oracle is the dry-run sim the caller supplies
        # (candidate text embedded in the zone and re-certified).
        if not embed(text):
            errs.append("still over the line budget (dry-run sim: the "
                        f"draft, at {len(text)} characters, physically "
                        "does not flow inside the corridor — trim it "
                        "further and re-derive, do not merely rephrase)")
    elif not fits(text, d, ft, max_w, max_lines):
        errs.append("still over the line budget")
    ratio = len(text) / max(1, len(orig))
    if ratio > 1.0:
        errs.append("longer than the original")
    elif ratio < 0.4:
        errs.append("collapsed below 40% of the original length")
    return errs


def _prompt(label: str, orig: str, max_lines: int, target: int,
            prev_errs: list[str] | None) -> str:
    p = (
        "You are condensing one section of a bird field guide so it fits a "
        "small e-ink plate. Section label: "
        f"'{label}'. Original text:\n<<<\n{orig}\n>>>\n"
        f"It must fit in at most {max_lines} rendered line(s) in a narrow "
        f"hand-lettered font.\n"
        "Rewrite the section SHORTER, obeying ALL rules:\n"
        "1. Keep EVERY number, measurement, unit and figure token EXACTLY "
        "as in the original (do not round, convert, or drop any).\n"
        "2. Preserve the full meaning in concise field-guide register; "
        "invent nothing new.\n"
        "3. Complete words only; NO ellipses of any kind (never '...', "
        "never '\u2026', no dash standing in for omitted text).\n"
        "4. Answer in English.\n"
        f"5. HARD CHARACTER LIMIT: the rewrite must be at most {target} "
        f"characters long, counting everything (spaces included). Count "
        f"them before answering; if your draft exceeds the limit, cut it "
        f"until it does. The limit is a hard physical constraint, not a "
        "style suggestion.\n"
    )
    if prev_errs:
        p += ("\nYour previous draft was REJECTED because: "
              + "; ".join(prev_errs)
              + ". Address each point specifically and try again.\n")
    return p


def _extract(candidate: object) -> str:
    """Tolerant extractor mirroring run_profile_local.extract_json."""
    if isinstance(candidate, dict):
        obj: object = candidate
    else:
        t = str(candidate).strip()
        t = re.sub(r"^```(?:json)?\s*", "", t)
        t = re.sub(r"\s*```$", "", t)
        start = t.find("{")
        if start < 0:
            raise ValueError("no JSON object in model output")
        obj, _end = json.JSONDecoder().raw_decode(t[start:])
    if not isinstance(obj, dict) or not isinstance(obj.get("text"), str):
        raise ValueError("missing 'text' string in model output")
    return " ".join(obj["text"].split())  # one line: the lettering wraps it


def _llm(prompt: str) -> str:
    """Chat-completion call (payload shaping mirrors run_profile_local:
    Qwen3.8, reasoning_effort 'low', json_schema). Returns raw content.
    Indirected so tests can substitute a stub."""
    payload = {
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": MAX_TOKENS,
        "reasoning_effort": "low",
        "response_format": {"type": "json_schema", "json_schema": SCHEMA},
    }
    req = urllib.request.Request(
        f"{BASE_URL}/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "Authorization": AUTH},
    )
    resp = json.load(urllib.request.urlopen(req, timeout=TIMEOUT_S))
    ch = resp["choices"][0]
    content = (ch.get("message", {}).get("content") or "").strip()
    if not content:
        # Self-describing failure: the classic mode is the thinking phase
        # consuming the completion budget (surface the token accounting so
        # the journal says WHY, not just 'empty').
        det = (resp.get("usage")
               or {}).get("completion_tokens_details", {})
        raise RuntimeError(
            f"empty model content (finish={ch.get('finish_reason')!r}, "
            f"completion_tokens={resp.get('usage', {}).get('completion_tokens')}, "
            f"reasoning_tokens={det.get('reasoning_tokens')} — the thinking "
            f"phase likely ate the budget; raise MAX_TOKENS)")
    return content


def _key(label: str, text: str, style: str, face_pt: int,
         max_w: float, max_lines: int, salt: str = "",
         target: str = "") -> str:
    raw = "|".join([MODEL, label, text, style, str(face_pt),
                    str(int(max_w)), str(max_lines), salt, target])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _cache_read(key: str) -> str | None:
    p = CACHE_DIR / f"{key}.json"
    if p.exists():
        try:
            return json.loads(p.read_text())["text"]
        except (json.JSONDecodeError, KeyError, OSError):
            return None
    return None


def _cache_write(key: str, text: str, meta: dict) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    (CACHE_DIR / f"{key}.json").write_text(
        json.dumps({"text": text, "model": MODEL, **meta}, indent=1))


def _log_entry(key: str, entry: dict) -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    p = LOG_DIR / f"{key}.json"
    log = json.loads(p.read_text()) if p.exists() else {"key": key, "attempts": []}
    log["attempts"].append(entry)
    p.write_text(json.dumps(log, indent=1, ensure_ascii=False))


def fit_text(text: str, *, label: str, d, ft, max_w: float, max_lines: int,
             style: str = "?", face_pt: int = 0, embed=None,
             salt: str = "", target_chars: int | None = None,
             ) -> tuple[str, str]:
    """Return (text, status) that provably fits the line budget.
    Status: 'as-written' | 'cache:<key12>' | 'model:<attempts>'.
    Raises RewordError when no safe rewrite is obtainable.

    `embed` (flow zones only): callable candidate_text -> bool, the
    DRY-RUN-SIM oracle replacing the static wrap check — a flow corridor
    is heterogeneous, so static (width, lines) math is not a valid
    feasibility predicate there. When given, `max_w`/`max_lines` steer
    the PROMPT only, and the cache is salted (acceptance is
    river/hero-specific, never portable across heroes).
    `target_chars`: an externally MEASURED hard character budget (sim-
    calibration, flow zones); overrides the analytic estimate in the
    prompt so the model aims at what the corridor demonstrably carries."""
    if embed is None and fits(text, d, ft, max_w, max_lines):
        return text, "as-written"
    key = _key(label, text, style, face_pt, max_w, max_lines, salt,
               str(target_chars) if target_chars is not None else "")
    cached = _cache_read(key)
    if (cached is not None
            and not _validate(cached, text, d, ft, max_w, max_lines, embed)):
        return cached, f"cache:{key[:12]}"
    if os.environ.get("PLATE_REWORD_OFFLINE") == "1":
        raise RewordError(
            f"section {label!r} over budget and rewording is disabled "
            "(PLATE_REWORD_OFFLINE=1)")
    target = (target_chars if target_chars is not None
              else _target_chars(d, ft, max_w, max_lines))
    errs: list[str] = []
    t0 = time.monotonic()
    for att in range(1, MAX_ATTEMPTS + 1):
        cand, raw = None, ""
        try:
            raw = _llm(_prompt(label, text, max_lines, target, errs or None))
            cand = _extract(raw)
        except Exception as e:  # network down / malformed reply
            err_list = [f"call failed: {type(e).__name__}: {e}"]
        else:
            err_list = _validate(cand, text, d, ft, max_w, max_lines, embed)
        _log_entry(key, {"attempt": att, "ok": not err_list,
                         "errors": err_list, "draft": cand,
                         "raw_tail": (raw or "")[-500:],
                         "oracle": "dry-run-sim" if embed else "static-wrap"})
        if not err_list:
            _cache_write(key, cand, {"label": label,
                                     "source_sha": hashlib.sha256(
                                         text.encode("utf-8")).hexdigest()[:12]})
            print(f"[reword] {label!r}: model rewrite accepted "
                  f"({att} attempt(s), {time.monotonic() - t0:.1f}s, "
                  f"cache {key[:12]})")
            return cand, f"model:{att}"
        errs = err_list
    raise RewordError(f"cannot safely reword section {label!r} within "
                      f"{max_lines} line(s): {errs}")
