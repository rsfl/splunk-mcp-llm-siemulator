# Start the local SIEMulator, install the Splunk indexes, and pull the test model.
param(
    [switch]$SkipValidation,
    [switch]$SkipModelPull
)

$ErrorActionPreference = 'Stop'
$labDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $labDir
. (Join-Path $labDir 'lab-env.ps1')

docker compose version | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Docker Compose is unavailable.' }
docker info --format '{{.ServerVersion}}' | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Docker Desktop is not running or is inaccessible.' }

if (-not (Test-Path -LiteralPath '.env')) {
    $existing = docker ps -a --filter 'name=^/security-range-splunk$' --format '{{.Names}}'
    if ($LASTEXITCODE -ne 0) { throw 'Could not check for an existing Splunk container.' }
    if ($existing) {
        throw 'An existing SIEMulator container was found but .env is missing. Restore its credentials in .env before starting.'
    }
    $password = 'P1!' + [Guid]::NewGuid().ToString('N')
    $hecToken = [Guid]::NewGuid().ToString()
    $litellmKey = 'sk-' + [Guid]::NewGuid().ToString('N')
    $webuiKey = [Guid]::NewGuid().ToString('N') + [Guid]::NewGuid().ToString('N')
    $bifrostKey = 'sk-bf-' + [Guid]::NewGuid().ToString('N')
    $lines = @(
        "SPLUNK_PASSWORD=$password"
        "SPLUNK_HEC_TOKEN=$hecToken"
        "LITELLM_MASTER_KEY=$litellmKey"
        "WEBUI_SECRET_KEY=$webuiKey"
        "BIFROST_VIRTUAL_KEY=$bifrostKey"
    )
    [IO.File]::WriteAllLines((Join-Path $labDir '.env'), $lines, (New-Object Text.UTF8Encoding($false)))
    Write-Host 'Created .env with unique local credentials. Keep this file private.'
}

foreach ($name in @('SPLUNK_PASSWORD', 'SPLUNK_HEC_TOKEN', 'LITELLM_MASTER_KEY', 'WEBUI_SECRET_KEY', 'BIFROST_VIRTUAL_KEY')) {
    Get-LabSetting -Name $name | Out-Null
}

$termsFlag = $null
try { $termsFlag = Get-LabSetting -Name 'SPLUNK_GENERAL_TERMS' } catch { }
if (-not $termsFlag) {
    Write-Host 'Splunk 10 requires acceptance of the current Splunk General Terms:'
    Write-Host 'https://www.splunk.com/en_us/legal/splunk-general-terms.html'
    if ((Read-Host 'After reading and agreeing, type accept') -ne 'accept') {
        throw 'Splunk General Terms were not accepted; lab startup stopped.'
    }
    $termsFlag = '--accept-sgt-current-at-splunk-com'
    Add-Content -LiteralPath (Join-Path $labDir '.env') -Value "SPLUNK_GENERAL_TERMS=$termsFlag"
}
if ($termsFlag -ne '--accept-sgt-current-at-splunk-com') {
    throw 'SPLUNK_GENERAL_TERMS must use the current accepted-terms flag.'
}
$env:SPLUNK_GENERAL_TERMS = $termsFlag

Write-Host 'Starting SIEMulator containers...'
docker compose up -d
if ($LASTEXITCODE -ne 0) { throw 'Docker Compose failed to start the lab.' }

& (Join-Path $labDir 'install-tas.ps1')
if ($LASTEXITCODE -ne 0) { throw 'Splunk TA and index setup failed.' }

if (-not $SkipModelPull) {
    Write-Host 'Pulling llama3.2 model...'
    docker exec security-range-ollama ollama pull llama3.2:latest
    if ($LASTEXITCODE -ne 0) { throw 'Ollama model pull failed.' }
}

if (-not $SkipValidation) {
    & (Join-Path $labDir 'validate-raw-hec.ps1')
    if ($LASTEXITCODE -ne 0) { throw 'HEC validation failed.' }
}

Write-Host 'SIEMulator is ready at http://localhost:8000 (user: admin; password: .env SPLUNK_PASSWORD).'
