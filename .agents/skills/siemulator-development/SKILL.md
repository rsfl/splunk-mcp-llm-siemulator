---
name: siemulator-development
description: Develop, debug, and verify the Windows Docker Compose SIEMulator, including Splunk ingestion, Ollama/MCP gateways, OpenWebUI, Promptfoo, and the optional Splunk 10 upgrade.
---

# SIEMulator development

Read the repository root `DEVELOPMENT_CONTRACT.md` and `DEVELOPMENT_STATUS.md` before working. The contract defines the local acceptance gate; the status file is the handoff for completed changes, prior local evidence, and open tests. Check `git status` and the relevant diff so existing uncommitted work is preserved.

Use the README for setup and the specific components involved. For live work, create or select an isolated local Compose project with private credentials and volumes. Exercise the affected route end to end: request or event generation, HEC or callback, Splunk indexing and search, and the OpenWebUI Pipe when changed. The fresh-lab default is Splunk 10.6.2; existing 9.4.x volumes need a supported intermediate upgrade through 10.2.x.

Run every test cited as evidence **locally** against the final files. A test passes only if its local command completes successfully. Record partial runs, timeouts, and inaccessible Docker as open work. Before reporting readiness, update `DEVELOPMENT_STATUS.md` with changed components, exact local commands and outcomes, live evidence, and remaining limits; update README when user-facing behavior changes. Do not infer a full Promptfoo or OWASP pass from smoke cases.
