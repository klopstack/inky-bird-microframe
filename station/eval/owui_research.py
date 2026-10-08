#!/usr/bin/env python3
"""OWUI research runner — the retrieval track's call_stage (2026-10-07).

Contract pinned by owui_research_probe.py against OWUI 0.11.4:
  * POST /api/v1/chats/new seeds the conversation (OWUI re-keys the
    message ids on save — harvest by POSITION, not by seeded id).
  * POST /api/chat/completions (stream=true, session_id,
    features.web_search) KICKS an async run and returns immediately.
  * Run state: GET /api/tasks/chat/{chat_id} -> {"task_ids":[...]}
    (the LEGACY /api/tasks path is the real one; /api/v1/tasks returns
    the SPA HTML shell). Idle = empty task_ids.
  * Harvest: GET /api/v1/chats/{chat_id} — the assistant message is
    the evidence trail: content + sources + (eventually) tool_calls.
    Everything is dumped verbatim; the digest only reports what is
    present. D-022: the artifact IS the audit — reruns are keyed by
    tag and never overwritten in place.

Usage:
  python3 owui_research.py --tag iucn-ab --model Qwen3.8 \
      --prompt-file artifacts/prompts/research-iucn.txt
"""
from __future__ import annotations

import argparse
import json
import os
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

BASE = "http://192.168.3.96:3000"
HERE = Path(__file__).resolve().parent
ART = HERE / "artifacts" / "owui-runs"


def load_token() -> str:
    for line in open(HERE / "secrets.env"):
        if line.startswith("OWUI_API_TOKEN="):
            return line.strip().split("=", 1)[1]
    raise SystemExit("OWUI_API_TOKEN missing from secrets.env")


def http(method: str, path: str, body: dict | None = None,
         tok: str = "", timeout: int = 900) -> tuple[int, bytes]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        BASE + path, data=data, method=method,
        headers={"Authorization": f"Bearer {tok}",
                 "Content-Type": "application/json"})
    try:
        r = urllib.request.urlopen(req, timeout=timeout)
        return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--model", default="Qwen3.8")
    ap.add_argument("--prompt", default="", help="inline prompt text")
    ap.add_argument("--prompt-file", default="")
    ap.add_argument("--web-search", action="store_const", const=True,
                    default=True)
    ap.add_argument("--code-interpreter", action="store_true")
    ap.add_argument("--poll-cap-s", type=int, default=900)
    args = ap.parse_args()

    prompt = args.prompt or Path(args.prompt_file).read_text().strip()
    if not prompt:
        raise SystemExit("need --prompt or --prompt-file")
    tok = load_token()
    t0 = time.time()

    # 1. seed chat
    uid, aid = str(uuid.uuid4()), str(uuid.uuid4())
    st, body = http("POST", "/api/v1/chats/new", {
        "chat": {"title": f"retrieval-track: {args.tag}",
                 "models": [args.model],
                 "history": {"currentId": aid, "messages": {
                     uid: {"id": uid, "role": "user", "content": prompt,
                           "timestamp": int(time.time()),
                           "models": [args.model],
                           "childrenIds": [aid]},
                     aid: {"id": aid, "role": "assistant", "content": "",
                           "parentId": uid, "childrenIds": [],
                           "model": args.model, "done": False,
                           "timestamp": int(time.time()) + 1}}}}},
        tok)
    if st != 200:
        raise SystemExit(f"chats/new {st}: {body[:300]!r}")
    cid = json.loads(body)["id"]
    print(f"[{args.tag}] chat {cid}", flush=True)

    # 2. kick the agentic run (async; stream returns immediately)
    st, body = http("POST", "/api/chat/completions", {
        "model": args.model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": True, "chat_id": cid, "id": aid,
        "session_id": f"retrieval-{args.tag}-{uuid.uuid4()}",
        "features": {"web_search": args.web_search,
                     "code_interpreter": args.code_interpreter,
                     "memory": False}},
        tok)
    if st != 200:
        raise SystemExit(f"kick {st}: {body[:400]!r}")
    print(f"[{args.tag}] kicked, polling tasks…", flush=True)

    # 3. poll until the run is idle AND the assistant message is done
    deadline = t0 + args.poll_cap_s
    last_sig = ""
    while time.time() < deadline:
        time.sleep(5)
        _, tb = http("GET", f"/api/tasks/chat/{cid}", None, tok, 30)
        try:
            busy = bool(json.loads(tb).get("task_ids"))
        except Exception:  # noqa: BLE001
            busy = True
        _, cb = http("GET", f"/api/v1/chats/{cid}", None, tok, 30)
        msgs = json.loads(cb)["chat"]["history"]["messages"]
        assts = [m for m in msgs.values() if m["role"] == "assistant"]
        done = bool(assts) and assts[-1].get("done") is True
        sig = (busy, done)
        if sig != last_sig:
            print(f"[{args.tag}] t={time.time()-t0:4.0f}s "
                  f"busy={busy} done={done}", flush=True)
            last_sig = sig
        if not busy and done:
            break
    else:
        print(f"[{args.tag}] WARNING: poll cap {args.poll_cap_s}s hit — "
              f"harvesting whatever landed", flush=True)

    # 4. harvest the evidence trail
    _, cb = http("GET", f"/api/v1/chats/{cid}", None, tok, 30)
    data = json.loads(cb)
    msgs = data["chat"]["history"]["messages"]
    asst = [m for m in msgs.values() if m["role"] == "assistant"][-1]

    out = ART / args.tag
    out.mkdir(parents=True, exist_ok=True)
    (out / "request.json").write_text(json.dumps(
        {"tag": args.tag, "model": args.model, "prompt": prompt,
         "features": {"web_search": args.web_search,
                      "code_interpreter": args.code_interpreter},
         "chat_id": cid, "elapsed_s": round(time.time() - t0, 1)},
        indent=1))
    (out / "messages.json").write_text(json.dumps(msgs, indent=1,
                                                  default=str))
    (out / "content.txt").write_text(asst.get("content") or "")
    digest = {k: asst.get(k) for k in
              ("content", "sources", "tool_calls", "metadata", "done")}
    for key in ("sources", "tool_calls", "metadata"):
        if isinstance(digest.get(key), (dict, list)):
            digest[key] = json.dumps(digest[key], default=str)[:1200]
    digest["content_head"] = (asst.get("content") or "")[:800]
    digest["content_len"] = len(asst.get("content") or "")
    (out / "digest.json").write_text(json.dumps(digest, indent=1,
                                                default=str))
    print(f"[{args.tag}] harvested -> {out}  "
          f"({time.time()-t0:.0f}s total, content "
          f"{digest['content_len']}c, "
          f"sources={'present' if asst.get('sources') else 'absent'}, "
          f"tool_calls={'present' if asst.get('tool_calls') else 'absent'})")


if __name__ == "__main__":
    main()
