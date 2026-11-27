"""One-shot live verification of a configured NitiSphere backend. Run from the backend folder:

    python scripts/verify_setup.py                 # all checks
    python scripts/verify_setup.py --skip-ai       # everything except real AI calls
    python scripts/verify_setup.py --reset-provider-overrides   # also clear model overrides saved in the database

Reads your real .env. Never prints keys, tokens or passwords. Uses tiny prompts (max ~48 output tokens) and only :free
OpenRouter models. Writes one temporary object to storage and deletes it. Exit code 1 if any check FAILED.
"""
import os
import sys
import time
import uuid
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
os.chdir(BACKEND)
sys.path.insert(0, str(BACKEND))

RESULTS: list[tuple[str, str, str]] = []


def rec(status: str, name: str, detail: str = ""):
    RESULTS.append((status, name, detail))
    print(f"[{status:^7}] {name}" + (f"  -  {detail}" if detail else ""), flush=True)


def check(name):
    def deco(fn):
        def run(*a, **k):
            try:
                return fn(*a, **k)
            except Exception as e:  # report, never crash the whole run
                rec("FAIL", name, f"{type(e).__name__}: {str(e)[:260]}")
        return run
    return deco


from app.core.config import env_override_warnings, get_settings  # noqa: E402

S = get_settings()
ARGS = set(sys.argv[1:])


@check("Configuration")
def cfg():
    rec("INFO", "Effective mode", f"AI_MOCK_MODE={S.AI_MOCK_MODE} AUTH_MODE={S.AUTH_MODE} STORAGE_BACKEND={S.STORAGE_BACKEND} ENVIRONMENT={S.ENVIRONMENT}")
    for w in env_override_warnings():
        rec("WARN", "OS environment variable overrides .env", w)
    rec("FAIL" if S.AI_MOCK_MODE else "PASS", "AI_MOCK_MODE is off", "mock mode is ON: every AI call returns sample text" if S.AI_MOCK_MODE else "")
    rec("PASS" if S.GEMINI_API_KEY else "WARN", "GEMINI_API_KEY present", "")
    rec("PASS" if S.OPENROUTER_API_KEY else "WARN", "OPENROUTER_API_KEY present", "")
    rec("PASS" if not (S.AUTH_MODE == "supabase" and S.SUPABASE_JWT_SECRET) else "INFO", "JWKS mode (JWT secret blank)", "")


@check("Database")
def db():
    from sqlalchemy import text
    from alembic.config import Config
    from alembic.runtime.migration import MigrationContext
    from alembic.script import ScriptDirectory
    from app.database.session import SessionLocal, engine
    with SessionLocal() as s:
        s.execute(text("select 1"))
    rec("PASS", "Database connection", S.DATABASE_URL.split("://")[0])
    with engine.connect() as c:
        cur = MigrationContext.configure(c).get_current_revision()
    head = ScriptDirectory.from_config(Config("alembic.ini")).get_current_head()
    rec("PASS" if cur == head else "FAIL", "Migrations at head", f"current={cur} head={head}" + ("" if cur == head else "  -> run: alembic upgrade head"))
    from app.models import ProviderConfig
    with SessionLocal() as s:
        rows = s.query(ProviderConfig).all()
        env = {"gemini": (S.GEMINI_MODEL_HEAVY, S.GEMINI_MODEL_LIGHT), "openrouter": (S.OPENROUTER_MODEL_HEAVY, S.OPENROUTER_MODEL_LIGHT)}
        if not rows:
            rec("PASS", "Provider overrides in database", "none: .env values are effective")
        for r in rows:
            diff = [f"{t}: db={v!r} vs .env={e!r}" for t, v, e in (("heavy", r.model_heavy, env.get(r.name, ("", ""))[0]), ("light", r.model_light, env.get(r.name, ("", ""))[1])) if v and v != e]
            rec("WARN" if diff or not r.enabled else "INFO", f"DB override for {r.name}", f"enabled={r.enabled} priority={r.priority} rpm={r.rpm_limit} daily={r.daily_limit} " + "; ".join(diff))
        if "--reset-provider-overrides" in ARGS and rows:
            for r in rows:
                r.model_heavy = ""; r.model_light = ""
            s.commit()
            rec("PASS", "Cleared model overrides in database", "models now come from .env (limits/priority/enabled untouched)")


@check("Supabase JWKS")
def jwks():
    import httpx
    if S.AUTH_MODE != "supabase":
        return rec("SKIP", "Supabase JWKS", "AUTH_MODE is not supabase")
    r = httpx.get(f"{S.SUPABASE_URL.rstrip('/')}/auth/v1/.well-known/jwks.json", timeout=20)
    keys = r.json().get("keys", []) if r.status_code == 200 else []
    rec("PASS" if keys else "FAIL", "Supabase JWKS endpoint", f"HTTP {r.status_code}, {len(keys)} key(s), algs={sorted({k.get('alg') for k in keys})}")


@check("Storage")
def storage():
    import httpx
    if S.STORAGE_BACKEND != "supabase":
        return rec("SKIP", "Supabase Storage", f"STORAGE_BACKEND={S.STORAGE_BACKEND}")
    from app.services.storage import SupabaseStorage
    st = SupabaseStorage(); path = f"_verify/{uuid.uuid4().hex}.txt"; data = b"nitisphere storage check"
    st.put(path, data, "text/plain"); rec("PASS", "Storage upload (private bucket)", S.SUPABASE_STORAGE_BUCKET)
    try:
        assert st.get(path) == data; rec("PASS", "Storage download via service key")
        url = st.signed_url(path, 60)
        if not url:
            rec("FAIL", "Signed URL generation")
        else:
            r = httpx.get(url, timeout=30); rec("PASS" if r.content == data else "FAIL", "Signed URL works", f"HTTP {r.status_code}")
            anon = httpx.get(f"{S.SUPABASE_URL.rstrip('/')}/storage/v1/object/public/{S.SUPABASE_STORAGE_BUCKET}/{path}", timeout=30)
            rec("PASS" if anon.status_code >= 400 else "FAIL", "Bucket is NOT publicly readable", f"anonymous read -> HTTP {anon.status_code}")
    finally:
        st.delete(path); rec("INFO", "Temporary object deleted")


def ai():
    from app.ai_providers.base import LLMRequest, RateLimitError, TransientProviderError
    from app.ai_providers.manager import REGISTRY, manager
    import json as _json
    if S.AI_MOCK_MODE:
        return rec("SKIP", "Live AI tests", "AI_MOCK_MODE is true; fix that first")
    cfgs = manager._effective_config()
    last_gemini = 0.0
    for name in ("gemini", "openrouter"):
        prov, c = REGISTRY[name], cfgs[name]
        if not prov.is_configured():
            rec("SKIP", f"{name} direct calls", "no API key"); continue
        for tier in ("heavy", "light"):
            model = c["models"][tier]
            if name == "openrouter" and not model.endswith(":free") and not S.ALLOW_PAID_MODELS:
                rec("SKIP", f"{name}/{tier} {model}", "not a :free model"); continue
            for mode in ("text", "json"):
                label = f"{name}/{tier} {mode} ({model})"
                wait = 7 - (time.monotonic() - last_gemini)
                if name == "gemini" and wait > 0 and last_gemini:
                    time.sleep(wait)  # stay under the free RPM
                req = LLMRequest(system="You are a connectivity test. Be terse.", prompt="Reply with the single word: pong" if mode == "text" else 'Reply with exactly this JSON and nothing else: {"ok": true}',
                                 json_mode=(mode == "json"), max_tokens=48, temperature=0)
                t0 = time.monotonic()
                try:
                    try:
                        r = prov.generate(req, model)
                    except (RateLimitError, TransientProviderError) as first:   # provider-side hiccup: wait and retry once
                        print(f"           ... {name}/{tier} {mode}: {type(first).__name__}; retrying once in 25 s", flush=True)
                        time.sleep(25)
                        r = prov.generate(req, model)
                    ms = int((time.monotonic() - t0) * 1000)
                    if mode == "json":
                        from app.ai_providers.manager import parse_json
                        ok = bool(parse_json(r.text).get("ok"))
                        rec("PASS" if ok else "FAIL", label, f"{ms} ms, valid JSON={ok}, tokens in/out={r.prompt_tokens}/{r.completion_tokens}")
                    else:
                        rec("PASS" if r.text.strip() else "FAIL", label, f"{ms} ms, reply={r.text.strip()[:30]!r}, tokens in/out={r.prompt_tokens}/{r.completion_tokens}")
                except Exception as e:
                    rec("FAIL", label, f"{type(e).__name__}: {str(e)[:300]}" + ("  [provider-side and persistent after one retry: try again later; the manager falls back to the other provider]" if isinstance(e, (RateLimitError, TransientProviderError)) else ""))
                if name == "gemini":
                    last_gemini = time.monotonic()
                else:
                    time.sleep(5)   # be gentle with the shared free OpenRouter pool
    # ---- through the manager: usage logging, fallback, limits
    from app.database.session import SessionLocal
    from app.models import UsageRecord
    def n_usage():
        with SessionLocal() as s:
            return s.query(UsageRecord).filter(UsageRecord.task == "verify").count()
    before = n_usage()
    try:
        r = manager.generate(LLMRequest(system="Connectivity test.", prompt="Reply with the single word: pong", task="verify", tier="light", json_mode=False, max_tokens=48, temperature=0))
        rec("PASS", "Manager call (normal chain)", f"served by {r.provider}/{r.model}")
    except Exception as e:
        rec("FAIL", "Manager call (normal chain)", f"{type(e).__name__}: {str(e)[:300]}")
    try:
        r = manager.generate(LLMRequest(system="Connectivity test.", prompt="Reply with the single word: pong", task="verify", tier="heavy", json_mode=False, max_tokens=48, temperature=0))
        degraded = r.model != cfgs[r.provider]["models"]["heavy"]
        rec("WARN" if degraded else "PASS", "Manager call (heavy tier)", f"served by {r.provider}/{r.model}" + ("  [heavy model unavailable right now; automatically served by the light model]" if degraded else ""))
    except Exception as e:
        rec("FAIL", "Manager call (heavy tier)", f"{type(e).__name__}: {str(e)[:300]}")
    rec("PASS" if n_usage() > before else "FAIL", "Usage row written to database", f"{n_usage() - before} new row(s)")
    if S.GEMINI_API_KEY and S.OPENROUTER_API_KEY:   # fallback test: break gemini's model in-process only (nothing is saved)
        orig = manager._effective_config
        def broken():
            c = orig(); c["gemini"]["models"] = {"heavy": "gemini-does-not-exist", "light": "gemini-does-not-exist"}; return c
        manager._effective_config = broken
        manager._cooldown.pop("openrouter", None); manager._cooldown.pop("gemini", None)   # earlier 429s must not hide the fallback attempt
        before = n_usage(); fb_err = None
        try:
            r = manager.generate(LLMRequest(system="Connectivity test.", prompt="Reply with the single word: pong", task="verify", tier="light", json_mode=False, max_tokens=48, temperature=0))
            rec("PASS" if r.provider == "openrouter" else "FAIL", "Fallback: failed Gemini -> OpenRouter", f"served by {r.provider}/{r.model}")
        except Exception as e:
            fb_err = e
        finally:
            manager._effective_config = orig
        with SessionLocal() as s:
            rows = s.query(UsageRecord).filter(UsageRecord.task == "verify").order_by(UsageRecord.created_at.desc()).limit(max(n_usage() - before, 1)).all()
        if fb_err is not None:
            reached = any(x.provider == "openrouter" for x in rows) or "openrouter:" in str(fb_err)
            rec("WARN" if reached else "FAIL", "Fallback: failed Gemini -> OpenRouter",
                ("the manager DID fall back to OpenRouter, but OpenRouter was rate-limited/unavailable, so success could not be shown now: " if reached else "") + f"{type(fb_err).__name__}: {str(fb_err)[:200]}")
        rec("PASS" if any(not x.success and x.provider == "gemini" for x in rows) else "FAIL", "Failure recorded in usage log", "gemini failure row present")
        manager._cooldown.pop("gemini", None)
    # rate-limit logic (local, no API call)
    manager._recent["_t"] = [time.monotonic()] * 3
    rec("PASS" if "per-minute limit" in (manager._check_limits("_t", {"rpm": 3, "daily": 10**9}) or "") else "FAIL", "Per-minute limit logic")
    manager._recent.pop("_t", None)


@check("Worker")
def worker():
    from app.database.session import SessionLocal
    from app.jobs.queue import enqueue, handler, process_available
    from app.models import Job
    ran = []
    @handler("verify_noop")
    def _h(payload, job):
        ran.append(payload.get("x")); return {"ok": True}
    with SessionLocal() as s:
        job = enqueue(s, "verify_noop", {"x": 1}); jid = job.id
    process_available()
    with SessionLocal() as s:
        st = s.get(Job, jid).status
        s.query(Job).filter(Job.id == jid).delete(); s.commit()
    rec("PASS" if ran and st == "succeeded" else "FAIL", "Durable job queue processes a job", f"status={st}")


@check("API")
def api():
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    rec("PASS" if c.get("/health").status_code == 200 else "FAIL", "GET /health")
    rec("PASS" if c.get("/api/projects").status_code == 401 else "FAIL", "Protected route rejects anonymous request")
    origin = S.cors_origins[0] if S.cors_origins else "http://localhost:5173"
    r = c.options("/api/projects", headers={"Origin": origin, "Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "authorization"})
    rec("PASS" if r.headers.get("access-control-allow-origin") == origin else "FAIL", "CORS allows frontend origin", origin)
    from app.services.email import send_email
    st, _ = send_email("x@example.com", "t", "t")
    rec("PASS" if st in ("not_configured", "sent") else "WARN", "Email layer starts without SMTP", f"status={st}")


if __name__ == "__main__":
    print(f"NitiSphere setup verification ({time.strftime('%Y-%m-%d %H:%M:%S')})\n")
    cfg(); db(); jwks(); storage(); worker(); api()
    if "--skip-ai" not in ARGS:
        check("AI")(ai)()
    print("\n=== SUMMARY ===")
    for k in ("PASS", "FAIL", "WARN", "SKIP"):
        print(f"{k}: {sum(1 for r in RESULTS if r[0] == k)}")
    for st, n, d in RESULTS:
        if st == "FAIL":
            print(f"  FAILED: {n} - {d}")
    sys.exit(1 if any(r[0] == "FAIL" for r in RESULTS) else 0)
