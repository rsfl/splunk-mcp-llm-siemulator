# Read a lab setting from an explicit argument, the process environment, or .env.
function Get-LabSetting {
    param(
        [Parameter(Mandatory = $true)][string]$Name,
        [string]$Value,
        [string]$EnvFile = (Join-Path $PSScriptRoot '.env')
    )

    if (-not [string]::IsNullOrWhiteSpace($Value)) {
        if ($Value -match 'replace-with') { throw "$Name still has a placeholder value." }
        return $Value
    }
    $fromProcess = [Environment]::GetEnvironmentVariable($Name)
    if (-not [string]::IsNullOrWhiteSpace($fromProcess)) {
        if ($fromProcess -match 'replace-with') { throw "$Name still has a placeholder value." }
        return $fromProcess
    }
    if (Test-Path -LiteralPath $EnvFile) {
        foreach ($line in Get-Content -LiteralPath $EnvFile) {
            $parts = $line.Split('=', 2)
            if ($parts.Count -eq 2 -and $parts[0].Trim() -eq $Name) {
                $result = $parts[1].Trim().Trim('"', "'")
                if (-not [string]::IsNullOrWhiteSpace($result) -and $result -notmatch 'replace-with') {
                    return $result
                }
            }
        }
    }
    throw "$Name is required. Set it in .env or pass it as a parameter."
}
