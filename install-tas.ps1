# install-tas.ps1
# Installs TA-ollama and TA-mcp into the running Splunk container,
# creates the ollama and mcp indexes via REST API, then restarts Splunk.
# Run AFTER docker-compose up -d and Splunk has finished initialising.

param(
    [string]$SplunkHost = "localhost",
    [string]$SplunkMgmtPort = "8089",
    [string]$SplunkUser = "admin",
    [string]$SplunkPassword,
    [string]$SplunkContainer = "security-range-splunk"
)

. (Join-Path $PSScriptRoot 'lab-env.ps1')
$SplunkPassword = Get-LabSetting -Name 'SPLUNK_PASSWORD' -Value $SplunkPassword
if ($PSVersionTable.PSVersion.Major -lt 6) {
    # Windows PowerShell lacks Invoke-RestMethod -SkipCertificateCheck.
    [System.Net.ServicePointManager]::ServerCertificateValidationCallback = { $true }
}

$baseUrl = "https://${SplunkHost}:${SplunkMgmtPort}"
$cred = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes("${SplunkUser}:${SplunkPassword}"))
$headers = @{ Authorization = "Basic $cred"; "Content-Type" = "application/x-www-form-urlencoded" }

function Invoke-SplunkRest {
    param([string]$Path, [string]$Method = "GET", [hashtable]$Body = @{}, [string]$Query = '')
    $uri = "$baseUrl$Path"
    try {
        $requestOptions = @{}
        if ($PSVersionTable.PSVersion.Major -ge 6) { $requestOptions.SkipCertificateCheck = $true }
        if ($Method -eq "GET") {
            $queryString = 'output_mode=json'
            if ($Query) { $queryString += "&$Query" }
            return Invoke-RestMethod -Uri "$uri`?$queryString" -Method GET -Headers $headers @requestOptions
        }
        $form = ($Body.GetEnumerator() | ForEach-Object { "$($_.Key)=$([Uri]::EscapeDataString($_.Value))" }) -join "&"
        return Invoke-RestMethod -Uri "$uri`?output_mode=json" -Method POST -Headers $headers -Body $form @requestOptions
    } catch {
        Write-Host "  [WARN] $Method $Path -> $($_.Exception.Message)" -ForegroundColor Yellow
        return $null
    }
}

Write-Host "=== TA Installation for Splunk MCP LLM SIEMulator ===" -ForegroundColor Cyan
Write-Host ""

# 1. Wait for Splunk to be ready
Write-Host "1. Waiting for Splunk REST API..." -ForegroundColor Blue
$ready = $false
for ($i = 0; $i -lt 20; $i++) {
    $r = Invoke-SplunkRest "/services/server/info"
    if ($r) { $ready = $true; break }
    Start-Sleep 5
}
if (-not $ready) {
    Write-Host "   ERROR: Splunk not reachable at ${baseUrl}" -ForegroundColor Red
    exit 1
}
Write-Host "   Splunk is ready." -ForegroundColor Green

# 2. Verify TAs are mounted
Write-Host ""
Write-Host "2. Verifying TA mounts in container..." -ForegroundColor Blue
$setupFailed = $false
docker exec $SplunkContainer test -d /opt/splunk/etc/apps/TA-ollama-releasev1 2>&1 | Out-Null
if ($LASTEXITCODE -eq 0) {
    Write-Host "   TA-ollama-releasev1: mounted" -ForegroundColor Green
} else {
    Write-Host "   TA-ollama-releasev1: NOT FOUND - check docker-compose.yml volume mounts" -ForegroundColor Red
    $setupFailed = $true
}
docker exec $SplunkContainer test -d /opt/splunk/etc/apps/TA-mcp-jsonrpc 2>&1 | Out-Null
if ($LASTEXITCODE -eq 0) {
    Write-Host "   TA-mcp-jsonrpc:      mounted" -ForegroundColor Green
} else {
    Write-Host "   TA-mcp-jsonrpc:      NOT FOUND - check docker-compose.yml volume mounts" -ForegroundColor Red
    $setupFailed = $true
}
docker exec $SplunkContainer test -d /opt/splunk/etc/apps/TA-llmgateway 2>&1 | Out-Null
if ($LASTEXITCODE -eq 0) {
    Write-Host "   TA-llmgateway:       installed via SPLUNK_APPS_URL" -ForegroundColor Green
} else {
    Write-Host "   TA-llmgateway:       NOT FOUND - check ta-llm-gateway_038.tgz mount and SPLUNK_APPS_URL" -ForegroundColor Red
    $setupFailed = $true
}

# 3. Create indexes via REST API
Write-Host ""
Write-Host "3. Creating indexes via REST API..." -ForegroundColor Blue

$indexes = @(
    @{ name = "ollama";      maxHotBuckets = "15"; maxMemMB = "200" },
    @{ name = "mcp";         maxHotBuckets = "10"; maxMemMB = "150" },
    @{ name = "llmgateway";  maxHotBuckets = "10"; maxMemMB = "150" }
)

foreach ($idx in $indexes) {
    $existing = Invoke-SplunkRest "/services/data/indexes/$($idx.name)"
    if ($existing) {
        Write-Host "   index=$($idx.name): already exists" -ForegroundColor Yellow
    } else {
        $r = Invoke-SplunkRest "/services/data/indexes" -Method POST -Body @{
            name          = $idx.name
            maxHotBuckets = $idx.maxHotBuckets
            maxMemMB      = $idx.maxMemMB
        }
        if ($r) {
            Write-Host "   index=$($idx.name): created" -ForegroundColor Green
        } else {
            Write-Host "   index=$($idx.name): creation failed" -ForegroundColor Red
            $setupFailed = $true
        }
    }
}

# 4. Restart Splunk to load TAs
Write-Host ""
Write-Host "4. Restarting Splunk to load TAs..." -ForegroundColor Blue
$r = Invoke-SplunkRest "/services/server/control/restart" -Method POST
if ($r) {
    Write-Host "   Restart initiated. Waiting for Splunk to come back up..." -ForegroundColor Green
} else {
    Write-Host "   Restart request failed - you may need to restart Splunk manually." -ForegroundColor Yellow
}

# 5. Verify TAs are loaded
Write-Host ""
Write-Host "5. Verifying TAs loaded..." -ForegroundColor Blue
$apps = $null
for ($i = 0; $i -lt 20; $i++) {
    Start-Sleep 5
    $apps = Invoke-SplunkRest "/services/apps/local" -Query 'count=0'
    if ($apps) { break }
}
if ($apps) {
    $appNames = $apps.entry | ForEach-Object { $_.name }
    if ("TA-ollama-releasev1" -in $appNames) {
        Write-Host "   TA-ollama-releasev1: loaded" -ForegroundColor Green
    } else {
        Write-Host "   TA-ollama-releasev1: not found in Splunk apps (check mount and restart)" -ForegroundColor Yellow
        $setupFailed = $true
    }
    if ("TA-mcp-jsonrpc" -in $appNames) {
        Write-Host "   TA-mcp-jsonrpc: loaded" -ForegroundColor Green
    } else {
        Write-Host "   TA-mcp-jsonrpc: not found in Splunk apps (check mount and restart)" -ForegroundColor Yellow
        $setupFailed = $true
    }
    if ("TA-llmgateway" -in $appNames) {
        Write-Host "   TA-llmgateway:  loaded" -ForegroundColor Green
    } else {
        Write-Host "   TA-llmgateway:  not found in Splunk apps (check SPLUNK_APPS_URL and restart)" -ForegroundColor Yellow
        $setupFailed = $true
    }
} else {
    $setupFailed = $true
}

Write-Host ""
Write-Host "=== TA installation complete ===" -ForegroundColor Cyan
Write-Host ""
Write-Host "Indexes created:" -ForegroundColor White
Write-Host "  index=ollama      <- TA-ollama monitors ./logs/ollama.log (sourcetype=ollama:server)" -ForegroundColor White
Write-Host "  index=mcp         <- TA-mcp monitors ./logs/mcp.log (sourcetype=mcp:jsonrpc)" -ForegroundColor White
Write-Host "  index=llmgateway  <- TA-llmgateway receives HEC events from Bifrost and LiteLLM" -ForegroundColor White
Write-Host ""
Write-Host "Splunk search to verify ingestion:" -ForegroundColor Yellow
Write-Host "  index=ollama OR index=mcp OR index=llmgateway | stats count by index, sourcetype" -ForegroundColor White
Write-Host ""
Write-Host "LLM Gateway endpoints:" -ForegroundColor White
Write-Host "  Bifrost:  http://localhost:8090/v1/chat/completions  (model: ollama/llama3.2)" -ForegroundColor White
Write-Host "  LiteLLM:  http://localhost:4001/v1/chat/completions  (model: llama3.2)" -ForegroundColor White
if ($setupFailed) { exit 1 }
exit 0
