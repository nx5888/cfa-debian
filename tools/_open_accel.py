#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_open_accel.py - OpenCode Smart Cache Proxy
============================================
OpenCode -> 127.0.0.1:8089 (this proxy) -> 10.0.0.11:8080 (Chat2API) -> Model

Cache: MD5( model + messages ) -> 10min TTL, 500 max entries
Stats: http://127.0.0.1:8089/_stats
"""
import hashlib
import json
import time
import threading
import os

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse
import requests

CACHE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "_cache", "llm_cache")
BACKEND_URL = "http://10.0.0.11:8080"
CACHE_TTL = 600
MAX_CACHE_ENTRIES = 500
FUZZY_DEPTH = 3  # default: match last 3 user/assistant msgs + system

app = FastAPI()
cache = {}
stats = {"hits": 0, "misses": 0, "fuzzy_hits": 0, "total": 0}
_lock = threading.Lock()

os.makedirs(CACHE_DIR, exist_ok=True)


def get_cache_key(body: dict, fuzzy: int = None) -> str:
    """fuzzy=N: only hash system + last N user/assistant messages, ignore older history"""
    model = body.get("model", "")
    messages = body.get("messages", [])
    depth = fuzzy if fuzzy is not None else FUZZY_DEPTH

    if depth > 0 and len(messages) > depth + 1:
        system_msgs = [m for m in messages if m.get("role") == "system"]
        recent = [m for m in messages if m.get("role") != "system"][-depth:]
        key_data = {"model": model, "messages": system_msgs + recent}
    else:
        key_data = {"model": model, "messages": messages}

    key_str = json.dumps(key_data, sort_keys=True, ensure_ascii=False)
    return hashlib.md5(key_str.encode()).hexdigest()


@app.get("/v1/models")
async def proxy_models():
    try:
        r = requests.get(f"{BACKEND_URL}/v1/models", timeout=10)
        return JSONResponse(content=r.json(), status_code=r.status_code)
    except Exception as e:
        return JSONResponse(content={"error": str(e)}, status_code=502)


@app.post("/v1/chat/completions")
async def proxy_chat(request: Request):
    body = await request.json()
    stats["total"] += 1

    if body.get("stream"):
        stats["misses"] += 1
        return await _stream_forward(body)

    cache_key = get_cache_key(body)
    fuzzy_key = get_cache_key(body, FUZZY_DEPTH) if FUZZY_DEPTH > 0 else cache_key

    # Level 1: exact match
    with _lock:
        if cache_key in cache:
            entry = cache[cache_key]
            if time.time() - entry["ts"] < CACHE_TTL:
                stats["hits"] += 1
                return JSONResponse(content=entry["response"])

    # Level 2: fuzzy match (last N messages)
    if fuzzy_key != cache_key:
        with _lock:
            if fuzzy_key in cache:
                entry = cache[fuzzy_key]
                if time.time() - entry["ts"] < CACHE_TTL:
                    stats["fuzzy_hits"] += 1
                    return JSONResponse(content=entry["response"])

    try:
        headers = dict(request.headers)
        headers.pop("host", None)
        r = requests.post(
            f"{BACKEND_URL}/v1/chat/completions",
            headers=headers,
            json=body,
            timeout=60
        )
        resp_data = r.json()

        with _lock:
            # Store under both fuzzy and exact keys
            cache[fuzzy_key] = {"response": resp_data, "ts": time.time()}
            if cache_key != fuzzy_key:
                cache[cache_key] = {"response": resp_data, "ts": time.time()}
            if len(cache) > MAX_CACHE_ENTRIES:
                oldest = min(cache.items(), key=lambda x: x[1]["ts"])
                del cache[oldest[0]]

        stats["misses"] += 1
        return JSONResponse(content=resp_data, status_code=r.status_code)
    except Exception as e:
        stats["misses"] += 1
        return JSONResponse(content={"error": str(e)}, status_code=502)


async def _stream_forward(body: dict):
    headers = {"Content-Type": "application/json"}
    r = requests.post(
        f"{BACKEND_URL}/v1/chat/completions",
        json=body,
        headers=headers,
        stream=True,
        timeout=120
    )
    return StreamingResponse(r.iter_content(chunk_size=1024), media_type="text/event-stream")


@app.get("/_stats")
async def get_stats():
    with _lock:
        total = max(stats["total"], 1)
        return {
            "hits": stats["hits"],
            "fuzzy_hits": stats["fuzzy_hits"],
            "misses": stats["misses"],
            "total": stats["total"],
            "exact_hit_rate_pct": round(stats["hits"] / total * 100, 1),
            "combined_hit_rate_pct": round((stats["hits"] + stats["fuzzy_hits"]) / total * 100, 1),
            "cache_size": len(cache),
            "max_cache": MAX_CACHE_ENTRIES,
            "ttl_seconds": CACHE_TTL,
            "fuzzy_depth": FUZZY_DEPTH
        }

@app.post("/_config")
async def set_config(request: Request):
    global FUZZY_DEPTH, CACHE_TTL, MAX_CACHE_ENTRIES
    body = await request.json()
    if "fuzzy_depth" in body:
        FUZZY_DEPTH = int(body["fuzzy_depth"])
    if "cache_ttl" in body:
        CACHE_TTL = int(body["cache_ttl"])
    if "max_entries" in body:
        MAX_CACHE_ENTRIES = int(body["max_entries"])
    with _lock:
        cache.clear()
        stats.update({"hits": 0, "misses": 0, "fuzzy_hits": 0, "total": 0})
    return {"fuzzy_depth": FUZZY_DEPTH, "cache_ttl": CACHE_TTL, "max_entries": MAX_CACHE_ENTRIES}


if __name__ == "__main__":
    print("CFA Smart Cache Proxy on http://127.0.0.1:8089")
    print(f"Backend: {BACKEND_URL}, TTL: {CACHE_TTL}s, Max: {MAX_CACHE_ENTRIES}, Fuzzy: last {FUZZY_DEPTH} msgs")
    print(f"Stats: http://127.0.0.1:8089/_stats | Config: POST /_config")
    uvicorn.run(app, host="127.0.0.1", port=8089, log_level="warning")
