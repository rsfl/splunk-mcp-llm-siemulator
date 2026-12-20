"""Install and exercise the Splunk Pipe in a fresh local OpenWebUI lab.

Usage: python tests/live_openwebui.py live-lab-splunk10
Credentials and the API token remain only in the ignored lab directory.
"""

import json
from pathlib import Path
import re
import secrets
import sys
import urllib.error
import urllib.request


lab = Path(sys.argv[1]).resolve()
root = Path(__file__).resolve().parents[1]
manifest = json.loads((lab / "manifest.json").read_text(encoding="utf-8"))
settings = dict(line.split("=", 1) for line in (lab / ".env").read_text(encoding="utf-8").splitlines() if "=" in line)
base = f"http://127.0.0.1:{manifest['ports']['3001']}"
session_file = lab / "webui-test-session.json"


def api(path, method="GET", payload=None, token=None):
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(base + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=120) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise RuntimeError(f"OpenWebUI {path} returned HTTP {exc.code}: {exc.read(400).decode(errors='replace')}") from exc


if session_file.exists():
    session = json.loads(session_file.read_text(encoding="utf-8"))
    if "password" not in session:
        raise RuntimeError("Local OpenWebUI test session predates password persistence; reset only the isolated OpenWebUI test volume")
    login = api("/api/v1/auths/signin", "POST", {
        "email": "admin@siemulator.local", "password": session["password"],
    })
    assert login and login.get("token"), login
    token = login["token"]
else:
    password = secrets.token_urlsafe(32)
    result = api("/api/v1/auths/signup", "POST", {
        "name": "SIEMulator Local Admin",
        "email": "admin@siemulator.local",
        "password": password,
    })
    assert result and result.get("role") == "admin" and result.get("token"), result
    token = result["token"]
    session_file.write_text(json.dumps({"password": password}), encoding="utf-8")
    print("Created first local OpenWebUI admin account")

function_id = "siemulator_splunk_pipe"
functions = api("/api/v1/functions/", token=token)
function = next((item for item in functions if item["id"] == function_id), None)
if function is None:
    function = api("/api/v1/functions/create", "POST", {
        "id": function_id,
        "name": "SIEMulator Splunk Pipe",
        "content": (root / "ollamafunction.py").read_text(encoding="utf-8"),
        "meta": {"description": "Local Splunk search and Ollama analysis"},
    }, token)
    assert function and function["id"] == function_id, function
    print("Imported the repository Splunk Pipe")

valves = api(f"/api/v1/functions/id/{function_id}/valves/update", "POST", {
    "splunk_host": "splunk", "splunk_port": "8089",
    "splunk_username": "admin", "splunk_password": settings["SPLUNK_PASSWORD"],
    "ollama_host": "ollama", "ollama_port": "11434", "ai_enabled": False,
}, token)
assert valves is not None, "Could not configure Splunk Pipe valves"
function = api(f"/api/v1/functions/id/{function_id}", token=token)
if not function["is_active"]:
    api(f"/api/v1/functions/id/{function_id}/toggle", "POST", {}, token)
assert api(f"/api/v1/functions/id/{function_id}", token=token)["is_active"]


def chat(message):
    result = api("/api/chat/completions", "POST", {
        "model": function_id,
        "messages": [{"role": "user", "content": message}],
        "stream": False,
    }, token)
    return result["choices"][0]["message"]["content"]


connection = chat("test splunk")
assert "SUCCESS: Splunk connection" in connection and "Version: 10.6.2" in connection, connection
print("OpenWebUI Pipe connection:", connection.replace("\n", " | "))

search = chat("index=mcp source=ollama-mcp-server | stats count as n")
count = re.search(r"(?m)^\s*n:\s*(\d+)\s*$", search)
assert count and int(count.group(1)) >= 12, search
print("OpenWebUI Pipe search returned the indexed MCP events")
print("PASS: local OpenWebUI function import, enablement, Splunk 10 connection, and live search")
