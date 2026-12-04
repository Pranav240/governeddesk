# Week 8: copy three values from api/.env into Google Secret Manager, for the Cloud Run API.
# Run it yourself:  powershell -ExecutionPolicy Bypass -File scripts\gcp-set-secrets.ps1
# It never prints a value. Each value goes through a temp file (PowerShell pipes add a newline,
# which would break the key) that is deleted right after. Older versions are disabled, so at most
# 3 versions are active (Secret Manager is free up to 6 active versions).
$ErrorActionPreference = "Stop"
$names = "SUPABASE_PUBLISHABLE_KEY", "SUPABASE_SECRET_KEY", "ANTHROPIC_API_KEY"
$envFile = Join-Path $PSScriptRoot "..\api\.env"

$values = @{}
foreach ($line in Get-Content $envFile) {
    if ($line -match '^\s*([A-Z_]+)\s*=\s*(.*)$' -and $names -contains $Matches[1]) {
        $values[$Matches[1]] = $Matches[2].Trim().Trim('"').Trim("'")
    }
}

foreach ($name in $names) {
    if (-not $values[$name]) { Write-Host "MISSING in api/.env: $name (skipped)"; continue }
    $tmp = [IO.Path]::GetTempFileName()
    try {
        [IO.File]::WriteAllText($tmp, $values[$name])  # no newline, no BOM
        $new = gcloud secrets versions add $name --data-file=$tmp --project governeddesk --format="value(name)"
        if ($LASTEXITCODE -ne 0) { throw "gcloud failed for $name" }
    } finally {
        Remove-Item $tmp -Force
    }
    $newId = $new.Split("/")[-1]
    $old = gcloud secrets versions list $name --filter="state=ENABLED" --format="value(name)" --project governeddesk |
        ForEach-Object { $_.Split("/")[-1] } | Where-Object { $_ -and $_ -ne $newId }
    foreach ($v in $old) { gcloud secrets versions disable $v --secret $name --project governeddesk --quiet | Out-Null }
    Write-Host "OK $name -> version $newId (older versions disabled: $(@($old).Count))"
}
