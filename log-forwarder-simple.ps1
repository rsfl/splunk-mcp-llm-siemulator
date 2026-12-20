# Simple Windows Log Forwarder - Rate Limited Version
param(
    [string]$HecToken,
    [string]$HecUrl = "http://localhost:8088/services/collector/event"
)

. (Join-Path $PSScriptRoot 'lab-env.ps1')
$HecToken = Get-LabSetting -Name 'SPLUNK_HEC_TOKEN' -Value $HecToken

Write-Host "Simple Log Forwarder - Testing HEC Connection" -ForegroundColor Green
Write-Host "Using HEC URL: $HecUrl" -ForegroundColor Yellow

# Test a single log entry
function Send-TestLog {
    param([string]$Message)
    
    try {
        $Payload = @{
            event = @{
                message = $Message
                source = "log-forwarder-test"
                timestamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
            }
            index = "main"
            sourcetype = "test:log"
        } | ConvertTo-Json -Depth 2 -Compress
        
        $Headers = @{
            "Authorization" = "Splunk $HecToken"
            "Content-Type" = "application/json"
        }
        
        Write-Host "Sending test message..." -ForegroundColor Cyan
        $Response = Invoke-WebRequest -Uri $HecUrl -Method Post -Headers $Headers -Body $Payload -TimeoutSec 10 -UseBasicParsing
        
        if ($Response.StatusCode -eq 200) {
            Write-Host "✅ SUCCESS: Log sent to Splunk HEC" -ForegroundColor Green
            Write-Host "Response: $($Response.Content)" -ForegroundColor Gray
        } else {
            Write-Host "❌ FAILED: Status $($Response.StatusCode)" -ForegroundColor Red
        }
        
    } catch {
        Write-Host "❌ ERROR: $($_.Exception.Message)" -ForegroundColor Red
    }
}

# Send a few test messages
Send-TestLog "Test message 1 - Log forwarder startup"
Start-Sleep 2
Send-TestLog "Test message 2 - HEC connectivity test"
Start-Sleep 2
Send-TestLog "Test message 3 - Windows log forwarder working"

Write-Host ""
Write-Host "Test complete. Check Splunk for logs in index=main" -ForegroundColor Yellow
Write-Host "Splunk Web: http://localhost:8000" -ForegroundColor White
Write-Host "Search: index=main" -ForegroundColor White
