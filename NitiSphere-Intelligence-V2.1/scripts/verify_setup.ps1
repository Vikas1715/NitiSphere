<#
 One command to verify a configured NitiSphere backend (Windows PowerShell). Run from anywhere:
     .\scripts\verify_setup.ps1                   # check everything (uses your real .env, tiny AI prompts)
     .\scripts\verify_setup.ps1 -Migrate          # first run: alembic upgrade head (additive migrations)
     .\scripts\verify_setup.ps1 -ClearOverrides   # remove Windows variables (User + this session) for every setting that is defined in backend\.env, so .env wins
     .\scripts\verify_setup.ps1 -FixMockEnv       # remove a leftover AI_MOCK_MODE Windows override (User + this session)
     .\scripts\verify_setup.ps1 -SkipAI -Tests    # no live AI calls; also run the pytest suite
     .\scripts\verify_setup.ps1 -ResetProviderOverrides   # clear model names saved in the database so .env wins
 Secrets are never printed.
#>
param([switch]$Migrate, [switch]$FixMockEnv, [switch]$ClearOverrides, [switch]$SkipAI, [switch]$Tests, [switch]$ResetProviderOverrides)
$ErrorActionPreference = "Stop"
$backend = Join-Path $PSScriptRoot "..\backend"
Set-Location $backend
if (-not (Test-Path ".venv\Scripts\Activate.ps1")) { python -m venv .venv }
. .\.venv\Scripts\Activate.ps1
pip install -q -r requirements-dev.txt

# Windows environment variables beat .env. Show every level for the settings that matter.
foreach ($n in "AI_MOCK_MODE","AUTH_MODE","STORAGE_BACKEND","DATABASE_URL","ENVIRONMENT") {
  $p = [Environment]::GetEnvironmentVariable($n,"Process"); $u = [Environment]::GetEnvironmentVariable($n,"User"); $m = [Environment]::GetEnvironmentVariable($n,"Machine")
  if ($p -or $u -or $m) {
    $show = { param($v) if ($n -in "DATABASE_URL") { if ($v) {"<set>"} else {"-"} } elseif ($v) {$v} else {"-"} }
    Write-Host ("OS env {0}: process={1} user={2} machine={3}" -f $n,(& $show $p),(& $show $u),(& $show $m)) -ForegroundColor Yellow
  }
}
if ($ClearOverrides) {
  $names = Get-Content ".env" | ForEach-Object { if ($_ -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=') { $Matches[1].ToUpper() } } | Sort-Object -Unique
  foreach ($n in $names) {
    $had = [Environment]::GetEnvironmentVariable($n,"Process") -or [Environment]::GetEnvironmentVariable($n,"User")
    if ($had) { [Environment]::SetEnvironmentVariable($n, $null, "User"); Remove-Item "Env:$n" -ErrorAction SilentlyContinue; Write-Host "Cleared Windows variable $n (values not shown); .env now applies." -ForegroundColor Green }
  }
  $isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
  $stuck = @()
  foreach ($n in $names) {
    if ([Environment]::GetEnvironmentVariable($n,"Machine")) {
      if ($isAdmin) { [Environment]::SetEnvironmentVariable($n, $null, "Machine"); Write-Host "Cleared MACHINE-level variable $n." -ForegroundColor Green }
      else { Write-Host "Machine-level variable $n exists: re-run this command in an Administrator PowerShell to remove it." -ForegroundColor Yellow }
    }
  }
  Write-Host "IMPORTANT: this script runs in a child process, so your CURRENT window still holds the old values. Close this window and open a new PowerShell (or run: Remove-Item Env:NAME for each cleared name)." -ForegroundColor Yellow
}
if ($FixMockEnv) {
  [Environment]::SetEnvironmentVariable("AI_MOCK_MODE", $null, "User")
  Remove-Item Env:AI_MOCK_MODE -ErrorAction SilentlyContinue
  Write-Host "Removed AI_MOCK_MODE from the User environment and this session. (A Machine-level value needs an Administrator shell.)" -ForegroundColor Green
}
if ($Migrate) { alembic upgrade head; if ($LASTEXITCODE -ne 0) { throw "alembic failed" } }

$argsList = @()
if ($SkipAI) { $argsList += "--skip-ai" }
if ($ResetProviderOverrides) { $argsList += "--reset-provider-overrides" }
python scripts\verify_setup.py @argsList
$code = $LASTEXITCODE
if ($Tests) { python -m pytest -q; if ($LASTEXITCODE -ne 0) { $code = 1 } }
exit $code
