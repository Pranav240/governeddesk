# Upgrade extras: copy the Redis, MongoDB and Razorpay values from api/.env into Google Secret Manager
# for the Cloud Run API, and set the public Razorpay key ID as a plain env var on the service.
# Run it yourself:  powershell -ExecutionPolicy Bypass -File scripts\gcp-set-upgrade-secrets.ps1
# It never prints a value. Same method as gcp-set-secrets.ps1: each value goes through a temp file
# (no trailing newline) that is deleted right after; older versions are disabled.
# The secrets were created empty beforehand (asia-south1, readable only by gd-api).
$ErrorActionPreference = "Stop"
$secrets = "REDIS_URL", "MONGODB_URI", "RAZORPAY_KEY_SECRET", "RAZORPAY_WEBHOOK_SECRET"
$names = $secrets + "RAZORPAY_KEY_ID"
$envFile = Join-Path $PSScriptRoot "..\api\.env"

# First line wins, the same as `uv run --env-file`.
$values = @{}
foreach ($line in Get-Content $envFile) {
    if ($line -match '^\s*([A-Z_]+)\s*=\s*(.*)$' -and $names -contains $Matches[1]) {
        if ($values.ContainsKey($Matches[1])) { Write-Host "WARNING: $($Matches[1]) appears more than once in api/.env; using the first"; continue }
        $values[$Matches[1]] = ($Matches[2] -replace '\s+#.*$', '').Trim().Trim('"').Trim("'")
    }
}
$checks = @{
    "REDIS_URL" = { param($v) $v -like "rediss://*" }               # TLS only
    "MONGODB_URI" = { param($v) $v -like "mongodb+srv://*" }
    "RAZORPAY_KEY_SECRET" = { param($v) $v.Length -ge 10 }
    "RAZORPAY_WEBHOOK_SECRET" = { param($v) $v.Length -ge 8 }
    "RAZORPAY_KEY_ID" = { param($v) $v -like "rzp_test_*" }         # test mode only
}
foreach ($name in $names) {
    $v = $values[$name]
    if (-not $v) { throw "MISSING in api/.env: $name (nothing was changed)" }
    if (-not (& $checks[$name] $v)) { throw "$name in api/.env does not look right (length $($v.Length), value not printed; nothing was changed)" }
}

foreach ($name in $secrets) {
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
    foreach ($o in $old) { gcloud secrets versions disable $o --secret $name --project governeddesk --quiet | Out-Null }
    Write-Host "OK $name -> version $newId (older versions disabled: $(@($old).Count))"
}

# The key ID is public by design (the browser gets it for Checkout), so it is a plain env var.
gcloud run services update governeddesk-api --region asia-south1 --project governeddesk `
    --update-env-vars "RAZORPAY_KEY_ID=$($values['RAZORPAY_KEY_ID'])" --quiet --format="value(status.latestReadyRevisionName)"
if ($LASTEXITCODE -ne 0) { throw "Cloud Run update failed" }
Write-Host "OK RAZORPAY_KEY_ID set on governeddesk-api (plain env var)"
