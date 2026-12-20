# Compatibility entry point for the current Docker Compose lab.
param(
    [switch]$Force,
    [switch]$TestOnly,
    [switch]$SkipBackup,
    [string]$HecToken
)

if ($HecToken) {
    throw 'Set SPLUNK_HEC_TOKEN in the private .env file instead of passing it on the command line.'
}

if ($TestOnly) {
    docker compose config --quiet
    exit $LASTEXITCODE
}

& (Join-Path $PSScriptRoot 'start-raw-hec-lab.ps1')
exit $LASTEXITCODE
