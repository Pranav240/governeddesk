# Upgrade phase 7: create the Azure Container App from the GHCR image. Run it yourself (it reads api/.env):
#   powershell -ExecutionPolicy Bypass -File scripts\azure-create-app.ps1
# It never prints a value. Only two values go to Azure: SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY
# (the same public pair the web app ships), stored as Container Apps secrets.
# Not sent: the Supabase secret key (a placeholder instead, so /ingest cannot work there), the
# Anthropic key (so no model call can be paid for), Redis, MongoDB, Razorpay. Only /health and
# /search are measured, and /search runs as the user under RLS.
# Same size class as Cloud Run (1 vCPU; Container Apps pairs it with 2 GiB, Cloud Run has 1 GiB),
# min 0 and max 1 replicas, like Cloud Run.
$ErrorActionPreference = "Stop"
$rg = "gd-phase7"; $envName = "gd-phase7-env"; $app = "gd-api-azure"
$image = "ghcr.io/pranav240/governeddesk-api:phase7"
$names = "SUPABASE_URL", "SUPABASE_PUBLISHABLE_KEY"
$envFile = Join-Path $PSScriptRoot "..\api\.env"

# First line wins, the same as `uv run --env-file`.
$values = @{}
foreach ($line in Get-Content $envFile) {
    if ($line -match '^\s*([A-Z_]+)\s*=\s*(.*)$' -and $names -contains $Matches[1] -and -not $values.ContainsKey($Matches[1])) {
        $values[$Matches[1]] = ($Matches[2] -replace '\s+#.*$', '').Trim().Trim('"').Trim("'")
    }
}
if (-not ($values["SUPABASE_URL"] -like "https://*.supabase.co")) { throw "SUPABASE_URL in api/.env does not look right (not printed)" }
if (-not ($values["SUPABASE_PUBLISHABLE_KEY"] -like "sb_publishable_*")) { throw "SUPABASE_PUBLISHABLE_KEY in api/.env does not look right (not printed)" }

$fqdn = az containerapp create -n $app -g $rg --environment $envName --image $image `
    --target-port 8080 --ingress external --min-replicas 0 --max-replicas 1 --cpu 1.0 --memory 2.0Gi `
    --secrets "supabase-url=$($values['SUPABASE_URL'])" "supabase-pub=$($values['SUPABASE_PUBLISHABLE_KEY'])" `
    --env-vars "SUPABASE_URL=secretref:supabase-url" "SUPABASE_PUBLISHABLE_KEY=secretref:supabase-pub" `
               "SUPABASE_SECRET_KEY=not-set-in-azure" "PORT=8080" `
    --query properties.configuration.ingress.fqdn -o tsv
if ($LASTEXITCODE -ne 0) { throw "az containerapp create failed" }
Write-Host "OK: https://$fqdn"
