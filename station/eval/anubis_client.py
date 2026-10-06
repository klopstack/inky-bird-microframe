#!/usr/bin/env python3
"""Minimal stdlib client for Cornell Lab-hosted sites behind Anubis
(macaulaylibrary.org, media.ebird.org, allaboutbirds.org).

Protocol reverse-engineered 2026-10-06 from the site-served JS
(`.within.website/x/cmd/anubis/static/js/main.mjs` + worker
`sha256-purejs.mjs`):
  1. GET url            -> challenge page + cookies
  2. solve: sha256(randomData + nonce, ascii) has >= difficulty leading
     zero BITS (worker: floor(d/2) full zero bytes + hi-nibble check)
     NOTE: input is plain concatenation, no separator.
  3. GET {base}/.within.website/x/cmd/anubis/api/pass-challenge
     ?id=..&response=<hexdigest>&nonce=..&elapsedTime=..   (sets cookie)
  4. GET url again      -> real content

Usage:
    from anubis_client import anubis_get
    html = anubis_get("https://media.ebird.org/catalog?...", headers={...})
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar

DEFAULT_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")


def _leading_zero_bits(b: bytes) -> int:
    n = 0
    for byte in b:
        if byte == 0:
            n += 8
            continue
        for k in range(7, -1, -1):
            if byte & (1 << k):
                return n
            n += 1
    return n


def _extract_json_after(html: str, marker: str) -> dict:
    i = html.find(marker)
    if i < 0:
        raise RuntimeError(f"marker {marker!r} not found")
    i = html.find("{", i)
    depth = 0
    for j in range(i, len(html)):
        if html[j] == "{":
            depth += 1
        elif html[j] == "}":
            depth -= 1
            if depth == 0:
                return json.loads(html[i:j + 1])
    raise RuntimeError("unterminated JSON after marker")


def solve_pow(random_data: str, difficulty: int) -> tuple[int, str]:
    nonce = 0
    while True:
        digest = hashlib.sha256((random_data + str(nonce)).encode("ascii")).digest()
        if _leading_zero_bits(digest) >= difficulty:
            return nonce, digest.hex()
        nonce += 1


def anubis_get(url: str, headers: dict | None = None, timeout: int = 60,
               max_attempts: int = 3) -> str:
    headers = dict(headers or {})
    headers.setdefault("User-Agent", DEFAULT_UA)
    headers.setdefault("Accept", "*/*")
    headers.setdefault("Accept-Language", "en-US,en;q=0.9")
    cj = CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    base = urllib.parse.urlsplit(url)
    site_base = f"{base.scheme}://{base.netloc}"
    last = ""
    for _ in range(max_attempts):
        req = urllib.request.Request(url, headers=headers)
        body = op.open(req, timeout=timeout).read().decode("utf-8", "replace")
        last = body
        m = re.search(r"<title>([^<]*)</title>", body)
        if not (m and "not a bot" in m.group(1).lower()):
            return body  # no challenge
        payload = _extract_json_after(body, 'id="anubis_challenge"')
        ch = payload["challenge"]
        rnd, cid, diff = ch["randomData"], ch["id"], int(ch["difficulty"])
        t0 = time.monotonic_ns()
        nonce, hex_digest = solve_pow(rnd, diff)
        pass_url = (f"{site_base}/.within.website/x/cmd/anubis/api/pass-challenge"
                    f"?id={cid}&response={hex_digest}&nonce={nonce}"
                    f"&redir={urllib.parse.quote(url, safe='')}"
                    f"&elapsedTime={(time.monotonic_ns() - t0) // 1_000_000}")
        op.open(urllib.request.Request(pass_url, headers=headers),
                timeout=timeout).read()
    raise RuntimeError(f"still challenged after {max_attempts} PoW rounds: {last[:200]}")
