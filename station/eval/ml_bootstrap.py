#!/usr/bin/env python3
"""Bootstrap Anubis auth cookies for Cornell Lab hosts with a REAL browser
(owner-prescribed, 2026-10-06): Chromium solves the PoW natively, the
resulting *-anubis-auth cookie (TTL ~1 week) is exported for plain HTTP
clients to replay (urllib/curl keep working until expiry).

Uses the pw-ml venv (isolated from the controller venv, D-021 hygiene):
    ~/.venvs/pw-ml/bin/python ml_bootstrap.py save   [URL]
    ~/.venvs/pw-ml/bin/python ml_bootstrap.py fetch  URL OUT
        (fetch replays the saved cookie jar via plain urllib)

Artifact: station/eval/.ml_cookies.json (chmod 600, git-ignored).
Targets: media.ebird.org (ML catalog), macaulaylibrary.org,
         allaboutbirds.org (see references/sources.toml).
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

COOKIE_FILE = Path(__file__).resolve().with_name(".ml_cookies.jar.json")
CONTROL_SHOT = Path(__file__).resolve().with_name("ml_last_shot.png")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")
DEFAULT_URL = ("https://media.ebird.org/catalog?view=list&all=true"
               "&taxonCode=dowwoo&mediaType=photo")


def cmd_save(url: str) -> None:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(user_agent=UA)
        pg = ctx.new_page()
        pg.goto(url, wait_until="domcontentloaded", timeout=90_000)

        def auth_cookie():
            for c in ctx.cookies():
                if "anubis-auth" in c["name"] and c["value"]:
                    return c
            return None

        got = None
        for _ in range(40):  # up to ~80 s for the PoW round trip
            got = auth_cookie()
            if got:
                break
            pg.wait_for_timeout(2000)
        pg.screenshot(path=str(CONTROL_SHOT), full_page=False)
        html = pg.content()
        still = "not a bot" in html.lower()
        cookies = ctx.cookies()
        browser.close()
    if not got:
        print(f"FAIL: no anubis-auth cookie (still challenged: {still}); "
              f"screenshot {CONTROL_SHOT}")
        sys.exit(1)
    COOKIE_FILE.write_text(json.dumps(cookies, indent=1))
    COOKIE_FILE.chmod(0o600)
    exp = got.get("expires", "?")
    print(f"OK: {len(cookies)} cookies -> {COOKIE_FILE}")
    print(f"    auth cookie {got['name']}@{got['domain']} expires {exp}")
    print(f"    still challenged after solve: {still}")


def _cookie_jar_from_file() -> CookieJar:
    cj = CookieJar()
    for c in json.loads(COOKIE_FILE.read_text()):
        import http.cookiejar as hj
        ck = hj.Cookie(version=0, name=c["name"], value=c["value"],
                       port=None, port_specified=False,
                       domain=c["domain"], domain_specified=bool(
                           c["domain"].startswith(".")),
                       domain_initial_dot=c["domain"].startswith("."),
                       path=c.get("path", "/"), path_specified=True,
                       secure=bool(c.get("secure")),
                       expires=c.get("expires"), discard=False,
                       comment=None, comment_url=None, rest={},
                       rfc2109=False)
        cj.set_cookie(ck)
    return cj


def cmd_fetch(url: str, out: Path) -> None:
    if not COOKIE_FILE.exists():
        print("no cookie jar; run 'save' first"); sys.exit(1)
    cj = _cookie_jar_from_file()
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept": "text/html", "Accept-Language": "en-US,en;q=0.9"})
    opener = urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(cj))
    body = opener.open(req, timeout=60).read()
    out.write_bytes(body)
    t = body.decode("utf-8", "replace")
    print(f"wrote {out} ({len(body):,}B) challenged={'not a bot' in t.lower()}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("save", help="open URL in Chromium, export auth cookie")
    s.add_argument("url", nargs="?", default=DEFAULT_URL)
    f = sub.add_parser("fetch", help="plain-HTTP fetch replaying the cookie jar")
    f.add_argument("url")
    f.add_argument("out")
    a = ap.parse_args()
    if a.cmd == "save":
        cmd_save(a.url)
    else:
        cmd_fetch(a.url, Path(a.out))
