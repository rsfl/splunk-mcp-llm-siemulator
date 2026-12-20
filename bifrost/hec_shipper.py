#!/usr/bin/env python3
# Reads Bifrost logs.db every 30s and ships new rows to Splunk HEC.
# Runs as a sidecar container alongside the Bifrost and Splunk containers.

import json
import os
import sqlite3
import time
import urllib.request
from datetime import datetime

HEC_URL   = os.environ.get("SPLUNK_HEC_URL", "http://splunk:8088/services/collector/event")
HEC_TOKEN = os.environ.get("SPLUNK_HEC_TOKEN", "")
DB_PATH   = os.environ.get("BIFROST_DB_PATH", "/app/data/logs.db")
INTERVAL  = int(os.environ.get("SHIP_INTERVAL", "30"))
CHECKPOINT_FILE = os.environ.get("SHIPPER_CHECKPOINT_FILE", "/app/state/checkpoint.json")


def read_checkpoint():
    try:
        with open(CHECKPOINT_FILE) as f:
            cursor = json.load(f)
            return (cursor["created_at"], int(cursor["rowid"]))
    except FileNotFoundError:
        return ("", 0)


def write_checkpoint(cursor):
    # Atomic replacement keeps the last successful position after a crash.
    pending = CHECKPOINT_FILE + ".tmp"
    with open(pending, "w") as f:
        json.dump({"created_at": cursor[0], "rowid": cursor[1]}, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(pending, CHECKPOINT_FILE)


def flatten(row):
    for field in ("token_usage", "input_history", "output_history", "tool_calls", "selected_key", "metadata"):
        raw = row.get(field)
        if raw and isinstance(raw, str):
            try:
                row[field] = json.loads(raw)
            except Exception:
                pass

    tu = row.pop("token_usage", None)
    if isinstance(tu, dict):
        row["prompt_tokens"]     = tu.get("prompt_tokens", 0)
        row["completion_tokens"] = tu.get("completion_tokens", 0)
        row["total_tokens"]      = tu.get("total_tokens", 0)
    else:
        row["prompt_tokens"] = row["completion_tokens"] = row["total_tokens"] = 0

    ih = row.pop("input_history", None) or []
    row["input_prompt"] = row["system_prompt"] = ""
    for m in (ih if isinstance(ih, list) else []):
        if isinstance(m, dict):
            if m.get("role") == "system" and not row["system_prompt"]:
                row["system_prompt"] = m.get("content", "")
            if m.get("role") == "user" and not row["input_prompt"]:
                c = m.get("content", "")
                row["input_prompt"] = " ".join(x.get("text", "") for x in c if isinstance(x, dict)) if isinstance(c, list) else str(c)

    oh = row.pop("output_history", None) or []
    row["output_text"] = ""
    row["tool_calls"]  = None
    for m in (oh if isinstance(oh, list) else []):
        if isinstance(m, dict) and m.get("role") == "assistant":
            if m.get("content") and not row["output_text"]:
                row["output_text"] = str(m["content"])
            if m.get("tool_calls") and row["tool_calls"] is None:
                row["tool_calls"] = m["tool_calls"]

    # Non-streaming chat completions land in output_message (single object),
    # not output_history (which Bifrost only populates for multi-turn/streamed
    # responses) -- fall back to it so output_text isn't silently empty.
    om = row.pop("output_message", None)
    if om and not row["output_text"]:
        if isinstance(om, str):
            try:
                om = json.loads(om)
            except Exception:
                om = None
        if isinstance(om, dict):
            if om.get("content"):
                row["output_text"] = str(om["content"])
            if om.get("tool_calls") and row["tool_calls"] is None:
                row["tool_calls"] = om["tool_calls"]

    sk = row.pop("selected_key", None)
    if isinstance(sk, dict):
        row["selected_key_name"] = sk.get("name", "")

    row["gateway"] = "bifrost"
    row.pop("raw_request", None)
    row.pop("raw_response", None)
    return row


def ship(rows, last_cursor):
    cursor = last_cursor
    sent = 0
    for row in rows:
        try:
            record = flatten(dict(row))
            next_cursor = (str(record["created_at"]), int(record.pop("_shipper_rowid")))
            payload = json.dumps({
                "time": datetime.fromisoformat(record["created_at"]).timestamp(),
                "event": record,
                "index": "llmgateway",
                "sourcetype": "llmgateway:bifrost",
                "source": "bifrost:sqlite",
            }, default=str).encode()
            req = urllib.request.Request(
                HEC_URL, data=payload,
                headers={"Authorization": "Splunk " + HEC_TOKEN, "Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5) as response:
                hec_result = json.load(response)
                if hec_result.get("code") != 0:
                    raise RuntimeError("Splunk HEC rejected event: " + str(hec_result))
            write_checkpoint(next_cursor)
            cursor = next_cursor
            sent += 1
        except Exception as e:
            print(f"[HECShipper] error: {e}")
            # Retry this row next cycle; later rows must not pass it.
            break
    if sent:
        print(f"[HECShipper] shipped {sent} bifrost events to Splunk")
    return cursor


def read_rows(cursor):
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.row_factory = sqlite3.Row
        return conn.execute(
            "SELECT rowid AS _shipper_rowid, * FROM logs "
            "WHERE created_at > ? OR (created_at = ? AND rowid > ?) "
            "ORDER BY created_at ASC, rowid ASC LIMIT 500",
            (cursor[0], cursor[0], cursor[1]),
        ).fetchall()
    finally:
        conn.close()


def run():
    if not HEC_TOKEN:
        raise RuntimeError("SPLUNK_HEC_TOKEN is required")
    print(f"[HECShipper] starting  db={DB_PATH} hec={HEC_URL} interval={INTERVAL}s")
    while True:
        if not os.path.exists(DB_PATH):
            print(f"[HECShipper] waiting for {DB_PATH}")
            time.sleep(INTERVAL)
            continue
        try:
            cursor = read_checkpoint()
            ship(read_rows(cursor), cursor)
        except Exception as e:
            print(f"[HECShipper] db error: {e}")
        time.sleep(INTERVAL)


if __name__ == "__main__":
    run()
