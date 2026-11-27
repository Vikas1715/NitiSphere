# Windows PowerShell: start backend in Mock AI + dev-login mode (no Supabase / API keys needed)
Set-Location "$PSScriptRoot\..\backend"
if (-not (Test-Path .venv)) { python -m venv .venv }
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
$env:AUTH_MODE = "dev"; $env:AI_MOCK_MODE = "true"; $env:STORAGE_BACKEND = "local"; $env:DATABASE_URL = "sqlite:///./dev.db"
$env:ADMIN_EMAILS = "admin@example.com"
uvicorn app.main:app --reload --port 8000
