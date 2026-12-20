#!/usr/bin/env python3
# Sends a lightweight heartbeat to Bifrost every 20 minutes so the
# web UI (which defaults to period=1h) always shows recent activity.

import json
import os
import time
import urllib.request

BIFROST_URL = os.environ.get("BIFROST_URL", "http://bifrost:8080/v1/chat/completions")
INTERVAL    = int(os.environ.get("KEEPALIVE_INTERVAL", str(20 * 60)))
VIRTUAL_KEY = os.environ.get("BIFROST_VIRTUAL_KEY", "")

PROMPT = "Respond with only the word: HEARTBEAT"

def ping():
    body = json.dumps({
        "model": "ollama/llama3.2",
        "messages": [{"role": "user", "content": PROMPT}],
        "max_tokens": 8,
        "stream": False,
    }).encode()
    req = urllib.request.Request(
        BIFROST_URL, data=body,
        headers={"Content-Type": "application/json", "x-bf-vk": VIRTUAL_KEY},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        d = json.load(r)
        return d["choices"][0]["message"]["content"].strip()[:20]

print(f"[keepalive] starting  interval={INTERVAL}s  target={BIFROST_URL}", flush=True)
while True:
    try:
        result = ping()
        print(f"[keepalive] OK  {result}", flush=True)
    except Exception as e:
        print(f"[keepalive] warn: {e}", flush=True)
    time.sleep(INTERVAL)
