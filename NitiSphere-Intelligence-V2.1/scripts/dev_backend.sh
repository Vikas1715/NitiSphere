#!/usr/bin/env bash
# macOS/Linux: start backend in Mock AI + dev-login mode (no Supabase / API keys needed)
set -e
cd "$(dirname "$0")/../backend"
[ -d .venv ] || python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
export AUTH_MODE=dev AI_MOCK_MODE=true STORAGE_BACKEND=local DATABASE_URL=sqlite:///./dev.db ADMIN_EMAILS=admin@example.com
uvicorn app.main:app --reload --port 8000
