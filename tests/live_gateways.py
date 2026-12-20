"""Exercise both local LLM gateways and verify their new Splunk TA fields.

Usage: python tests/live_gateways.py live-lab-splunk10
Requires the local llama3.2 model and the installed llmgateway index.
"""

import base64
from datetime import datetime, timezone
import json
from pathlib import Path
import ssl
import sys
import time
import urllib.parse
import urllib.request


lab = Path(sys.argv[1]).resolve()
manifest = json.loads((lab / "manifest.json").read_text(encoding="utf-8"))
settings = dict(line.split("=", 1) for line in (lab / ".env").read_text(encoding="utf-8").splitlines() if "=" in line)
marker = "siemulator-10-upgrade-" + datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")


def post_gateway(port, model, header):
    payload = json.dumps({
        "model": model, "messages": [{"role": "user", "content": f"Say OK for {marker}"}],
        "max_tokens": 8, "stream": False,
    }).encode()
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}/v1/chat/completions", data=payload,
        headers={"Content-Type": "application/json", **header},
    )
    with urllib.request.urlopen(req, timeout=180) as response:
        result = json.load(response)
    assert result.get("choices"), result
    return result["choices"][0]["message"].get("content", "")


print("Bifrost reply:", post_gateway(
    manifest["ports"]["8090"], "ollama/llama3.2",
    {"x-bf-vk": settings["BIFROST_VIRTUAL_KEY"]},
)[:80])
print("LiteLLM reply:", post_gateway(
    manifest["ports"]["4001"], "llama3.2",
    {"Authorization": "Bearer " + settings["LITELLM_MASTER_KEY"]},
)[:80])

auth = base64.b64encode(f"admin:{settings['SPLUNK_PASSWORD']}".encode()).decode()
tls = ssl._create_unverified_context()


def search(spl):
    body = urllib.parse.urlencode({
        "search": "search " + spl, "earliest_time": "-15m", "latest_time": "now",
        "exec_mode": "oneshot", "output_mode": "json",
    }).encode()
    req = urllib.request.Request(
        f"https://127.0.0.1:{manifest['ports']['8089']}/services/search/jobs?output_mode=json",
        data=body, headers={"Authorization": "Basic " + auth},
    )
    with urllib.request.urlopen(req, context=tls, timeout=60) as response:
        return json.load(response)["results"]


for attempt in range(20):
    rows = search(
        f'index=llmgateway "{marker}" | stats count as n by sourcetype'
    )
    observed = {row["sourcetype"] for row in rows if int(row["n"]) > 0}
    if {"llmgateway:bifrost", "llmgateway:litellm"} <= observed:
        break
    time.sleep(5)
else:
    raise AssertionError(f"Gateway events missing after polling: {rows}")

for sourcetype in ("llmgateway:bifrost", "llmgateway:litellm"):
    rows = search(
        f'index=llmgateway sourcetype="{sourcetype}" "{marker}"'
        " | head 1 | table _time created_at llmgateway_gateway llmgateway_model llmgateway_input_prompt llmgateway_output_text"
    )
    assert rows and rows[0].get("llmgateway_gateway") and rows[0].get("llmgateway_input_prompt"), (sourcetype, rows)
    if sourcetype == "llmgateway:bifrost":
        event_time = datetime.fromisoformat(rows[0]["_time"])
        source_time = datetime.fromisoformat(rows[0]["created_at"])
        assert abs((event_time - source_time).total_seconds()) < 1, rows[0]
    print(sourcetype, "fields:", sorted(rows[0]))

print("PASS: both local gateways answered and both telemetry paths were searchable with TA fields")
