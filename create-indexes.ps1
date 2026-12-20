# Seed existing Splunk indexes via HEC. Run install-tas.ps1 first.
param(
    [string]$HecToken,
    [string]$HecUrl = "http://localhost:8088/services/collector/event"
)

. (Join-Path $PSScriptRoot 'lab-env.ps1')
$HecToken = Get-LabSetting -Name 'SPLUNK_HEC_TOKEN' -Value $HecToken

Write-Host "Seeding Splunk indexes with test events..." -ForegroundColor Green

$indexes = @(
    @{name="ollama"; event="Ollama index test - $(Get-Date)"},
    @{name="mcp"; event="MCP index test - $(Get-Date)"},
    @{name="llmgateway"; event="LLM gateway index test - $(Get-Date)"}
)

foreach ($idx in $indexes) {
    try {
        $payload = @{
            event = @{
                message = $idx.event
                timestamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
                source = "index-creator"
            }
            index = $idx.name
            sourcetype = "test:create_index"
        } | ConvertTo-Json -Depth 2 -Compress
        
        $headers = @{
            "Authorization" = "Splunk $HecToken"
            "Content-Type" = "application/json"
        }
        
        Write-Host "Seeding index: $($idx.name)..." -ForegroundColor Yellow
        $response = Invoke-WebRequest -Uri $HecUrl -Method Post -Headers $headers -Body $payload -TimeoutSec 10 -UseBasicParsing
        
        if ($response.StatusCode -eq 200) {
            Write-Host "✅ Successfully sent event to $($idx.name)" -ForegroundColor Green
        } else {
            Write-Host "❌ Failed to seed $($idx.name): $($response.StatusCode)" -ForegroundColor Red
        }
        
        Start-Sleep 1
        
    } catch {
        Write-Host "❌ Error creating $($idx.name): $($_.Exception.Message)" -ForegroundColor Red
    }
}

Write-Host ""
Write-Host "Index seeding complete!" -ForegroundColor Green
Write-Host "Wait 30 seconds, then search in Splunk:" -ForegroundColor Yellow
Write-Host "  index=* | stats count by index" -ForegroundColor White
