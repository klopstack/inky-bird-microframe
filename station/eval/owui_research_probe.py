#!/usr/bin/env python3
"""Open WebUI agentic-loop research probe (2026-10-07, retrieval track).

Validates the owner-proposed contract on OWUI 0.11.4 (inference host,
SearXNG-backed web_search): a profile-style research prompt must come
back WITH an auditable evidence trail — the assistant message's
tool_calls / metadata must show a real web_search, not recollection.

Steps (per owner sketch, tuned to 0.11):
  1. POST /api/v1/chats/new      — seed a user+assistant message pair
  2. POST /api/chat/completions  — stream=true, session_id,
                                    features.web_search=true only
  3. drain the SSE stream (the run is synchronous on the stream)
  4. GET  /api/v1/chats/{id}     — final content + tool evidence

Stdlib only. Token from secrets.env (OWUI_API_TOKEN).
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
import uuid

BASE = "http://192.168.3.96:3000"
HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = "Qwen3.8"

SMOKE_PROMPT = (
    "Research task (use web search, then open the page you find):\n"
    "Find the current IUCN Red List category for the Downy Woodpecker "
    "(Dryobates pubescens) on the official iucnredlist.org assessment "
    "page. Report concisely:\n"
    "1. the exact IUCN category,\n"
    "2. the URL of the page you read it from,\n"
    "3. the assessment year.\n"
    "Only report what the page states."
)


def load_token() -> str:
    for line in open(os.path.join(HERE, "secrets.env")):
        if line.startswith("OWUI_API_TOKEN="):
            return line.strip().split("=", 1)[1]
    raise SystemExit("OWUI_API_TOKEN missing from secrets.env")


def http(method: str, path: str, body: dict | None = None,
         tok: str = "", timeout: int = 900) -> tuple[int, bytes]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"Authorization": f"Bearer {tok}",
                                          "Content-Type": "application/json"})
    try:
        r = urllib.request.urlopen(req, timeout=timeout)
        return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def main() -> None:
    tok = load_token()
    user_id, asst_id = str(uuid.uuid4()), str(uuid.uuid4())
    t0 = time.time()

    # 1. create chat
    st, body = http("POST", "/api/v1/chats/new", {
        "chat": {
            "title": "retrieval-track: owui research probe",
            "models": [MODEL],
            "history": {
                "currentId": asst_id,
                "messages": {
                    user_id: {"id": user_id, "role": "user",
                              "content": SMOKE_PROMPT,
                              "timestamp": int(time.time()),
                              "models": [MODEL], "childrenIds": [asst_id]},
                    asst_id: {"id": asst_id, "role": "assistant",
                              "content": "", "parentId": user_id,
                              "childrenIds": [], "model": MODEL,
                              "done": False, "timestamp": int(time.time()) + 1},
                },
            },
        },
    }, tok)
    if st != 200:
        print(f"FATAL chats/new: {st} {body[:400]!r}")
        raise SystemExit(1)
    chat_id = json.loads(body)["id"]
    print(f"chat created: {chat_id}", flush=True)

    # 2. fire the agentic completion (stream drains = run complete)
    payload = {"model": MODEL,
               "messages": [{"role": "user", "content": SMOKE_PROMPT}],
               "stream": True, "chat_id": chat_id, "id": asst_id,
               "session_id": f"retrieval-probe-{uuid.uuid4()}",
               "features": {"web_search": True,
                            "code_interpreter": False,
                            "memory": False}}
    req = urllib.request.Request(
        BASE + "/api/chat/completions", data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {tok}",
                 "Content-Type": "application/json"})
    try:
        resp = urllib.request.urlopen(req, timeout=900)
        chunks, sse_lines = 0, []
        while True:
            raw = resp.readline()
            if not raw:
                break
            line = raw.decode(errors="replace").rstrip("\n")
            if line.startswith("data:"):
                sse_lines.append(line[5:].strip())
                chunks += 1
        print(f"stream drained: {chunks} SSE events in "
              f"{time.time() - t0:.1f}s", flush=True)
        (open(os.path.join(HERE, "artifacts", "owui-smoke.sse"), "w")
            .write("\n".join(sse_lines)))
    except urllib.error.HTTPError as e:
        print(f"FATAL completions: {e.code} {e.read()[:600]!r}")
        raise SystemExit(1)

    # 3. fetch the stored conversation — the evidence trail
    st, body = http("GET", f"/api/v1/chats/{chat_id}", None, tok, 60)
    hist = (json.loads(body).get("chat", {})
            .get("history", {}).get("messages", {}))
    final = hist.get(asst_id, {})
    out = {
        "chat_id": chat_id,
        "final_keys": sorted(final.keys()),
        "done": final.get("done"),
        "content": final.get("content", "")[:2000],
        "tool_calls": final.get("tool_calls"),
        "metadata": {k: (v[:400] if isinstance(v, str) else v)
                     for k, v in (final.get("metadata") or {}).items()},
        "all_message_ids": sorted(hist.keys()),
    }
    json.dump(out, open(os.path.join(HERE, "artifacts",
                                     "owui-smoke-evidence.json"), "w"),
              indent=1, default=str)
    print(json.dumps({k: v for k, v in out.items() if k != "content"},
                     indent=1, default=str)[:2500])
    print("----- FINAL CONTENT -----")
    print(out["content"])
    print(f"TOTAL {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
