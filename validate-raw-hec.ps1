# Validate the HTTP HEC endpoint and the index created by install-tas.ps1.
param(
    [string]$HecUrl = 'http://localhost:8088',
    [string]$HecToken
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'lab-env.ps1')
$HecToken = Get-LabSetting -Name 'SPLUNK_HEC_TOKEN' -Value $HecToken
$headers = @{ Authorization = "Splunk $HecToken" }

try {
    $health = Invoke-RestMethod -Uri "$HecUrl/services/collector/health" -Headers $headers -Method Get
    if ($health.text -ne 'HEC is healthy') {
        throw "Unexpected HEC health response: $($health | ConvertTo-Json -Compress)"
    }
    $headers['Content-Type'] = 'text/plain'
    $uri = "$HecUrl/services/collector/raw?index=ollama&sourcetype=test:validation&source=validation_script"
    $event = "$(Get-Date -Format o) Raw HEC validation test"
    $result = Invoke-RestMethod -Uri $uri -Headers $headers -Body $event -Method Post
    if ($result.code -ne 0) {
        throw "HEC rejected validation event: $($result | ConvertTo-Json -Compress)"
    }
    Write-Host 'HEC validation passed. Search: index=ollama source=validation_script' -ForegroundColor Green
    exit 0
} catch {
    Write-Error "HEC validation failed: $_"
    exit 1
}
