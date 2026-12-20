"""Local Splunk 10 and TA acceptance checks for an isolated SIEMulator lab.

Usage: python tests/live_splunk10.py live-lab-splunk10
Run after install-tas.ps1, validate-raw-hec.ps1, and seed-mcp-index.ps1.
"""

import base64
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
base = f"https://127.0.0.1:{manifest['ports']['8089']}"
auth = base64.b64encode(f"admin:{settings['SPLUNK_PASSWORD']}".encode()).decode()
tls = ssl._create_unverified_context()


def request(path, data=None):
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    req = urllib.request.Request(
        base + path,
        data=body,
        headers={"Authorization": "Basic " + auth},
    )
    with urllib.request.urlopen(req, context=tls, timeout=60) as response:
        return json.load(response)


def search(spl):
    return request("/services/search/jobs?output_mode=json", {
        "search": "search " + spl,
        "earliest_time": "-1h",
        "latest_time": "now",
        "exec_mode": "oneshot",
        "output_mode": "json",
    })["results"]


version = request("/services/server/info?output_mode=json")["entry"][0]["content"]["version"]
assert version.startswith("10.6.2"), version
print("Splunk version:", version)

for name, expected in (
    ("TA-ollama-releasev1", "0.1.6"),
    ("TA-mcp-jsonrpc", "0.1.4"),
    ("TA-llmgateway", "0.3.8"),
):
    app = request(f"/services/apps/local/{name}?output_mode=json")["entry"][0]["content"]
    assert app["version"] == expected, (name, app.get("version"))
    print(f"{name}: {expected}")

indexes = request("/services/data/indexes?count=0&output_mode=json")["entry"]
names = {entry["name"] for entry in indexes}
assert {"ollama", "mcp", "llmgateway"} <= names, names
print("Indexes: ollama, mcp, llmgateway")

hec = search("index=ollama source=validation_script | stats count as n")
assert int(hec[0]["n"]) >= 1, hec
print("Fresh HEC events:", hec[0]["n"])

mcp = search("index=mcp source=ollama-mcp-server sourcetype=mcp:jsonrpc | stats count as n")
assert int(mcp[0]["n"]) >= 12, mcp
print("MCP JSON-RPC events:", mcp[0]["n"])

fields = search('index=mcp source=ollama-mcp-server method="tools/call" | head 1 | table method mcp.tool_name mcp.tool_action mcp.message_type')
assert fields and fields[0].get("mcp.tool_name") and fields[0].get("mcp.tool_action"), fields
print("MCP TA field extraction:", fields[0])

server = search('index=ollama sourcetype=ollama:server http_method=POST | head 1 | table http_method uri_path response_time_ms duration')
assert server and server[0].get("http_method") and server[0].get("uri_path"), server
print("Ollama server TA fields:", server[0])

marker = "siemulator-ollama-ta-" + str(time.time_ns())
for sourcetype, event in (
    ("ollama:prompts", {"model": "llama3.2", "prompt": marker, "response": "local test response"}),
    ("ollama:api", {"model": "llama3.2", "operation": marker}),
):
    payload = json.dumps({"index": "ollama", "sourcetype": sourcetype, "time": time.time(), "event": event}).encode()
    req = urllib.request.Request(
        f"http://127.0.0.1:{manifest['ports']['8088']}/services/collector/event",
        data=payload,
        headers={"Authorization": "Splunk " + settings["SPLUNK_HEC_TOKEN"], "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as response:
        assert json.load(response)["code"] == 0

for sourcetype, field in (("ollama:prompts", "prompt"), ("ollama:api", "operation")):
    for attempt in range(12):
        rows = search(f'index=ollama sourcetype="{sourcetype}" "{marker}" | head 1 | table {field} model')
        if rows and rows[0].get(field) == marker and rows[0].get("model") == "llama3.2":
            break
        time.sleep(2)
    else:
        raise AssertionError((sourcetype, rows))
    print(f"{sourcetype}: searchable JSON fields")

print("PASS: local Splunk 10.6.2 runtime, three TA versions/indexes, HEC/search, MCP and Ollama TA fields")
