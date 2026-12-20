# TA-ollama v0.1.6 Release Notes

Tested on Splunk Enterprise 10.6.2 and with the Splunk Cloud AppInspect checks (cloud, private_victoria, victoria: 0 failures). No changes to the app ID, sourcetypes or HEC setup.

### Bug Fixes
- **Prompts and responses are searchable again**: the old redaction transform rewrote the whole event and kept only a fragment of the prompt. Prompt and response text is now indexed intact. Masking is opt-in (see props.conf)
- **Secret masking in `ollama:server` now works**: the old rule left API keys and bearer tokens in clear text. Bearer, Basic, API key, access/refresh/auth token, password and secret values are now masked, and tokenizer lines such as `EOS token = 128009` are left alone
- `duration` and `vendor_action` were always empty and are now populated
- `response_time_ms` now handles hours (`1h2m3.5s`) and nanoseconds
- Only GIN access lines are tagged `web`. Other Ollama log lines no longer reach the Web data model with `action=allowed`
- `uri_path` no longer contains the query string, which is in `uri_query`
- Replaced INDEXED_EXTRACTIONS with search-time JSON (`KV_MODE = json`) for `ollama:prompts` and `ollama:api`
- Windows monitor path corrected to `%LOCALAPPDATA%\Ollama\server*.log`

### Changes
- Removed fields that Ollama does not log and that held placeholder values: `bytes_in`, `bytes_out`, `http_content_type`, `http_user_agent`, `http_referrer`
- New eventtype `ollama_server_log` for non-HTTP server lines
- Added `sc_admin` write access in default.meta for Splunk Cloud
- README rewritten: compatibility, log paths, masking, time zones and upgrade notes
- README searches now use the `ollama_index` macro and the eventtypes, and no longer use removed fields
- Documentation links point to github.com/rsfl/ta-ollama
- Linux log rotation example (GitHub) uses `copytruncate`, so Ollama keeps writing to the active log after rotation

### Upgrade Notes
- Masking and prompt changes apply to newly indexed data only. Events already indexed by 0.1.5 keep their old content
- Update any search that uses the removed fields, or that expects the query string in `uri_path`

