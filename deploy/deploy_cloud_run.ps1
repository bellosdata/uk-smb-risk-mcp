<#
.SYNOPSIS
    One-command scale-to-zero deployment of BellosData UK SMB Risk MCP to Google Cloud Run (London / europe-west2).
.EXAMPLE
    .\deploy\deploy_cloud_run.ps1 -ProjectId "bellosdata" -Region "europe-west2"
#>
param(
    [Parameter(Mandatory = $true)]
    [string]$ProjectId,

    [string]$Region = "europe-west2",
    [string]$ServiceName = "uk-smb-risk-mcp",
    [string]$RepoName = "bellosdata-mcp",
    [string]$PublicBaseUrl = "",
    [string]$UpgradeCheckoutUrl = "https://bellosdata.com/upgrade/uk-smb-risk"
)

$ErrorActionPreference = "Continue"
$env:CLOUDSDK_METRICS_ENVIRONMENT = "datacloud.antigravity"

Write-Host "==> Deploying $ServiceName to Cloud Run (Project: $ProjectId | Region: $Region)" -ForegroundColor Cyan

# 1. Ensure Artifact Registry repo exists
gcloud artifacts repositories describe $RepoName --location=$Region --project=$ProjectId 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "==> Creating Artifact Registry Docker repo '$RepoName' in $Region..." -ForegroundColor Yellow
    gcloud artifacts repositories create $RepoName `
        --repository-format=docker `
        --location=$Region `
        --project=$ProjectId `
        --description="BellosData MCP Server Containers"
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

# 2. Build & push lean Cloud Run image using Cloud Build
$Tag = (Get-Date -Format "yyyyMMdd-HHmmss")
$ImageUri = "$Region-docker.pkg.dev/$ProjectId/$RepoName/${ServiceName}:$Tag"
Write-Host "==> Building container image via Cloud Build: $ImageUri" -ForegroundColor Cyan
gcloud builds submit `
    --project=$ProjectId `
    --region=$Region `
    --config=cloudbuild.yaml `
    --substitutions="_REGION=$Region,_SERVICE=$ServiceName,_REPO=$RepoName,_TAG=$Tag" `
    .
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

# 3. Deploy to Cloud Run directly as authenticated user (scale-to-zero, 256Mi)
Write-Host "==> Deploying $ImageUri to Cloud Run..." -ForegroundColor Cyan
gcloud run deploy $ServiceName `
    --project=$ProjectId `
    --region=$Region `
    --platform=managed `
    --image=$ImageUri `
    --allow-unauthenticated `
    --min-instances=0 `
    --max-instances=5 `
    --memory=256Mi `
    --cpu=1 `
    --concurrency=80 `
    --update-env-vars="ENABLE_APIFY_BILLING=false,ENFORCE_FREEMIUM_GATES=true,FREE_MONTHLY_VET_LIMIT=10,TELEMETRY_DB_PATH=/tmp/telemetry.db,UPGRADE_CHECKOUT_URL=$UpgradeCheckoutUrl" `
    --quiet
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

# 4. Sync PUBLIC_BASE_URL to live URL
$ServiceUrl = (gcloud run services describe $ServiceName --region=$Region --project=$ProjectId --format="value(status.url)").Trim()
$FinalBaseUrl = if ($PublicBaseUrl) { $PublicBaseUrl.TrimEnd("/") } else { $ServiceUrl.TrimEnd("/") }

gcloud run services update $ServiceName `
    --region=$Region `
    --project=$ProjectId `
    --update-env-vars="PUBLIC_BASE_URL=$FinalBaseUrl" `
    --quiet
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host ""
Write-Host "DEPLOYMENT COMPLETE!" -ForegroundColor Green
Write-Host "  Live Service URL      : $FinalBaseUrl"
Write-Host "  MCP Endpoint          : $FinalBaseUrl/mcp"
Write-Host "  Social Bio Skill Page : $FinalBaseUrl/get-skill?ref=tiktok"
Write-Host "  Lemon Squeezy Webhook : $FinalBaseUrl/webhooks/lemonsqueezy"
Write-Host "  Paddle Webhook        : $FinalBaseUrl/webhooks/paddle"
