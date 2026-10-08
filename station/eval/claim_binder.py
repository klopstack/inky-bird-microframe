#!/usr/bin/env python3
"""Deterministic claim binder — v1 (retrieval track, 2026-10-08).

The text-world twin of artifact_probe: a claim's verbatim quote must be
CONTAINED in the evidence the research run actually stored, re-verified
locally, no model in the loop. If the model misquoted, the binder FAILS —
the run's prose is not the evidence, the bytes are.

Evidence base per run (messages.json), in priority order:
  * PRIMARY — the full tool transcript in the assistant message's
    `output` list: function_call {name, arguments{"url":...}, call_id}
    linked to its function_call_output {call_id, output[{text:...}]} by
    call_id. These hold the COMPLETE rendered page text the run fetched.
  * SECONDARY — sources[].document: OWUI source-chip previews, capped at
    ~503 chars per source (platform preview, measured 2026-10-08).
    Appended, not substituted.

Normalization (deliberately conservative):
  * unicode NFKC; curly quotes/dashes/apostrophes -> ASCII; common
    exotic spaces (NBSP, thin, em, hair, ZWSP, LS/PS) -> space or drop
  * whitespace runs collapsed to a single space
Quotes containing an ellipsis (…) or "..." are split at the mark; every
segment of >= MIN_SEG chars must match contiguously. A casefolded second
pass runs only if the strict pass fails and is reported as FUZZY
(typography/case drift — surfaced, never silently accepted).

Usage:
  python3 claim_binder.py --runs <artifact-dir>[,<dir>...] --claims <json>
claims json: [{ "id": str, "run_tag": str(dir basename), "quote": str,
                "provenance_class": "SOURCE"|"OWNER-OBS"|"STYLE",
                "note": str? }]
Exit 1 if any quote is MISSING; 0 if all FOUND or FUZZY.
"""
from __future__ import annotations

import argparse
import json
import re
import unicodedata
from pathlib import Path

REPL_TABLE = {
    "\u201c": '"', "\u201d": '"',        # “ ”
    "\u2018": "'", "\u2019": "'", "\u201a": "'",  # ‘ ’ ‚
    "\u2013": "-", "\u2014": "-",        # – —
    "\u2010": "-", "\u2011": "-",        # ‐ ‑
    "\u00a0": " ",                       # NBSP
    "\u2009": " ", "\u2002": " ", "\u2003": " ",  # thin/en/em space
    "\u200b": "",                        # ZWSP
    "\u2028": " ", "\u2029": " ",        # LS PS
}
ELLIPSIS = ("\u2026", "…", "...")
MIN_SEG = 12


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s)
    for a, b in REPL_TABLE.items():
        s = s.replace(a, b)
    out, prev_ws = [], False
    for ch in s:
        if ch.isspace():
            if not prev_ws:
                out.append(" ")
            prev_ws = True
        else:
            out.append(ch)
            prev_ws = False
    return "".join(out).strip()


def segments(quote: str) -> list[str]:
    parts = re.split(r"(\u2026|\.\.\.)", quote)
    segs = [norm(p) for p in parts
            if p not in ELLIPSIS and p.strip()]
    return [s for s in segs if len(s) >= MIN_SEG]


def gather_docs(msgs: dict) -> list[tuple[str, str]]:
    """Per-URL evidence bytes for a run: full tool outputs first (the
    assistant `output` transcript), then the ~503-char chip previews."""
    by_url: dict[str, list[str]] = {}
    calls: dict[str, str] = {}
    for m in msgs.values():
        for ev in (m.get("output") or []):
            etype = ev.get("type")
            if etype == "function_call":
                try:
                    args = json.loads(ev.get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = {}
                calls[ev.get("call_id")] = (
                    args.get("url")
                    or f"search::{args.get('query', '?')}")
            elif etype == "function_call_output":
                key = calls.get(ev.get("call_id"))
                texts = [p.get("text", "")
                         for p in (ev.get("output") or [])
                         if isinstance(p, dict)]
                if key and any(t.strip() for t in texts):
                    by_url.setdefault(key, []).extend(texts)
    for m in msgs.values():
        for src in (m.get("sources") or []):
            srcid = src.get("source")
            url = (srcid.get("id")
                   if isinstance(srcid, dict) else srcid)
            blob = "\n".join(src.get("document") or [])
            if blob:
                by_url.setdefault(str(url), []).append(blob)
    return [(url, norm("\n".join(parts))) for url, parts in by_url.items()]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", required=True)
    ap.add_argument("--claims", required=True)
    args = ap.parse_args()

    runs: dict[str, list[tuple[str, str]]] = {}
    for d in args.runs.split(","):
        d = d.strip()
        if not d:
            continue
        tag = Path(d.rstrip("/")).name
        msgs = json.loads((Path(d) / "messages.json").read_text())
        runs[tag] = gather_docs(msgs)
    claims = json.loads(Path(args.claims).read_text())

    fails = 0
    for c in claims:
        tag = c["run_tag"]
        segs = segments(c["quote"])
        verdict, hit = "MISSING", None
        if not segs:
            verdict = "TOO-SHORT"
        else:
            for url, blob in runs.get(tag, []):
                ok_strict = all(seg in blob for seg in segs)
                ok_fuzzy = (not ok_strict) and all(
                    seg.casefold() in blob.casefold() for seg in segs)
                if ok_strict or ok_fuzzy:
                    verdict = "FOUND" if ok_strict else "FUZZY"
                    hit = url
                    break
        status = "OK  " if verdict in ("FOUND", "FUZZY") else "FAIL"
        if verdict not in ("FOUND", "FUZZY"):
            fails += 1
        print(f"{status} [{c['id']:24s}] {verdict:9s} "
              f"class={c.get('provenance_class', '-'):11s} "
              f"segs={len(segs)} {hit or ''}")
    print(f"RESULT: {len(claims) - fails}/{len(claims)} quotes bound, "
          f"{fails} missing")
    raise SystemExit(1 if fails else 0)


if __name__ == "__main__":
    main()
