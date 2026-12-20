# SIEMulator development contract

This contract applies to changes in this Windows Docker Compose SIEMulator. It defines the evidence needed before describing a change as ready.

## Work from the recorded state

1. Read [DEVELOPMENT_STATUS.md](DEVELOPMENT_STATUS.md), the relevant README section, and the current Git diff before editing. Preserve already working behavior and uncommitted user work.
2. Make scoped changes. Keep credentials and generated lab state in ignored `.env` and `live-lab/`; never put secrets, tokens, or private Promptfoo results in tracked files.
3. Use a fresh, isolated Compose project for live integration work. Do not reuse or alter existing `security-range-*` containers or their volumes. The generator in `create-isolated-lab.py` creates the ignored `live-lab` project and refuses to overwrite one.
4. Treat `docker-compose.yml` (Splunk 10.6.2) as the fresh-lab default and `splunk10-upgrade.override.yaml` (Splunk 10.2.11) as the intermediate step for existing 9.4.x volumes. Follow Splunk's supported upgrade path; never boot 9.4.x volumes directly with the 10.6.2 default. Upgrade only after explicit Splunk terms acceptance and a backup when lab data matters.

## Local acceptance gate

- **Every test used as pass evidence must actually run locally and pass locally.** CI, a remote report, a previous run, a mock, or a screenshot alone cannot establish the current change's local pass.
- Run the tests applicable to the changed code and the original failing behavior. For Python changes, run the relevant local Python tests and syntax checks. For Compose, PowerShell, Splunk configuration, gateway, or Pipe changes, validate that configuration locally and run the affected path end to end in an isolated local lab.
- Runtime, ingestion, or upgrade work needs live local evidence: healthy services; the expected version and TA/index state; HEC ingest **and** Splunk search; gateway request **and** indexed telemetry where affected; OpenWebUI Pipe connection **and** a real search where affected. A service merely starting is insufficient.
- A failed, timed out, skipped, or unrun test is **not a pass**. Record it and its cause. A bounded smoke test establishes only the cases it exercised; do not describe a full suite as passed from a subset.
- Before claiming readiness, review the full diff, run the applicable local gate again against the final files, and record the exact commands, local result, date, and limitations in `DEVELOPMENT_STATUS.md`. If the local gate cannot run, report the work as unverified or incomplete.

## Completion record

For each development batch, update `DEVELOPMENT_STATUS.md` with: changed components and why; versions and environment; locally executed commands and results; live integration evidence; open failures or unrun suites; and the next action. Update README usage instructions when setup, versions, commands, or user behavior change. Commit and push only when the user requests those actions; otherwise provide commands if asked.
