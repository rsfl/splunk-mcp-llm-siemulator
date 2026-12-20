# TA-ollama: Splunk Add-on for Ollama

by Rod Soto

**Version 0.1.6. Tested on Splunk Enterprise 10 (10.6.2) and with the Splunk Cloud AppInspect checks (0 failures).**

TA-ollama brings Ollama server logs, prompts, responses and API telemetry into Splunk, with field mappings for the CIM Web data model.

## Compatibility (v0.1.6)

| Platform | Status |
|---|---|
| **Splunk Enterprise 10** | **Tested on 10.6.2**: install, upgrade from v0.1.5, HEC `/event` and `/raw`, file monitoring, field extraction and masking |
| **Splunk Cloud Platform** | **Tested with Splunk AppInspect 4.4.1 Cloud checks** (`cloud`, `private_victoria`, `victoria`): 0 errors, 0 failures |
| Ollama | Server logs from 0.40.22 on macOS; earlier releases tested with 0.13.1 |

Splunk Cloud results come from AppInspect, the tool Splunk uses to vet apps, not from a live Cloud stack.
On Splunk Cloud, collect `ollama:server` logs with a forwarder on the Ollama host, or send data over HEC.

## Data sources

| Sourcetype | Data | Collected by | Eventtype |
|---|---|---|---|
| `ollama:server` | HTTP access lines (GIN) | File monitor | `ollama_server` (tag `web`) |
| `ollama:server` | Other server messages | File monitor | `ollama_server_log` |
| `ollama:prompts` | Prompts and responses (JSON) | HEC | `ollama_prompts` |
| `ollama:api` | API telemetry (JSON) | HEC | `ollama_api` |

## Installation

1. Download the add-on from [Splunkbase](https://splunkbase.splunk.com/app/8024) or [GitHub](https://github.com/rsfl/ta-ollama).
2. In Splunk Web, go to Apps > Manage Apps > Install app from file, then restart if asked.
3. Set up a file monitor for `ollama:server` (see Log locations). All inputs are disabled by default.
4. Optional: create a HEC token for `ollama:prompts` and `ollama:api`.

### Log locations

| OS | Path |
|---|---|
| Windows | `%LOCALAPPDATA%\Ollama\server.log` |
| macOS | `~/.ollama/logs/server.log` |
| Linux | journald by default; `/var/log/ollama/ollama.log` once file logging is set up |

Linux file logging steps: https://github.com/rsfl/ta-ollama#linux-file-logging-setup

Example `local/inputs.conf`:
```ini
[monitor:///var/log/ollama/ollama.log]
disabled = 0
index = main
sourcetype = ollama:server
```

### Sending prompts over HEC

```bash
curl -k https://<splunk-host>:8088/services/collector/event \
  -H "Authorization: Splunk <hec-token>" \
  -d '{"time": 1766239200, "sourcetype": "ollama:prompts", "event": {"model": "llama3", "prompt": "hello", "response": "Hi there"}}'
```

### Time zones and timestamps

- GIN access lines have no time zone. If the Ollama host is not in the same zone as Splunk, set `TZ` for `[ollama:server]` in `local/props.conf` on the forwarder or indexer. Otherwise access lines and other server messages from the same host will be hours apart.
- HEC `/event` uses the `time` value in the HEC envelope, not the one inside your JSON. The `/raw` endpoint reads `time` from the JSON.

## Prompts, responses and masking

- **Prompt and response text is indexed as sent and is searchable.** Limit access to the index if prompts may hold sensitive data.
- **Masking prompts is opt-in.** Copy the commented `SEDCMD-redact_prompts` line from `default/props.conf` into `local/props.conf` under `[ollama:prompts]`.
- **Credentials in `ollama:server` logs are masked before indexing:** bearer and basic credentials, API keys, tokens, passwords and secrets in common `key=value` and header formats, plus email addresses.

## Fields

| Events | Fields |
|---|---|
| HTTP access lines (CIM Web) | `src`, `dest`, `action`, `status`, `url`, `http_method`, `method`, `uri_path`, `uri_query`, `http_response_code`, `response_time`, `response_time_ms`, `duration` (seconds), `site`, `dest_port`, `transport`, `protocol`, `web_method`, `vendor_action`, `category` |
| All `ollama:server` events | `app`, `product`, `vendor_product`, `code_source` (for example `server.go:1332`, when logged) |
| `ollama:prompts`, `ollama:api` | Every JSON key you send, plus `model_name` for `ollama:api` |

Ollama does not log request or response sizes, user agent, referrer or content type, so the add-on does not set those fields.

## Example searches

```spl
`ollama_index` eventtype=ollama_server tag=web
| stats count by action, src, dest, http_method, status, uri_path, url, protocol
```
Slowest requests (response_time_ms and duration are numeric):
```spl
`ollama_index` eventtype=ollama_server
| sort - response_time_ms
| table _time src http_method uri_path uri_query status response_time_ms duration
```
Server messages that are not HTTP requests:
```spl
`ollama_index` eventtype=ollama_server_log
| stats count by code_source
```
Prompts and responses:
```spl
`ollama_index` eventtype=ollama_prompts
| table _time model prompt response
```
API telemetry:
```spl
`ollama_index` eventtype=ollama_api
| stats count by model
```
The `ollama_index` macro covers index=main and index=ollama. If your data is in another index, override the macro in local/macros.conf.

With the Splunk Common Information Model add-on installed:
```spl
| datamodel Web search
| search Web.vendor_product="Ollama API Server"
| rename Web.* as *
| stats count by _time src dest url http_method status
```

## Upgrading from v0.1.5

- `bytes_in`, `bytes_out`, `http_content_type`, `http_user_agent` and `http_referrer` were removed because they only held placeholder values. Update any search that uses them.
- `uri_path` no longer includes the query string. Use `uri_query`.
- Only HTTP access lines are tagged `web`. Use `eventtype=ollama_server_log` for other server messages.
- Prompt and masking changes apply to newly indexed data. Events indexed by v0.1.5 keep their old content.

See CHANGELOG.md for the full history.

## Requirements

- Splunk Enterprise or Splunk Cloud Platform (see Compatibility)
- Ollama server with GIN access logging, which is on by default
- HTTP Event Collector, for `ollama:prompts` and `ollama:api`

## License

MIT License. See LICENSE for details.

## Support

- Author: Rod Soto (rod@rodsoto.net)
- Issues: https://github.com/rsfl/ta-ollama/issues
