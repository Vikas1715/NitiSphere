"""Provider adapters against a faked HTTP layer (no network, no keys). Live checks: scripts/verify_setup.py."""
import httpx
import pytest

from app.ai_providers.base import LLMRequest, ModelUnavailableError, ProviderAuthError, RateLimitError, TransientProviderError
from app.ai_providers.gemini import GeminiProvider
from app.ai_providers.openrouter import OpenRouterProvider
from app.core.config import get_settings


def resp(status, js):
    return httpx.Response(status, json=js, request=httpx.Request("POST", "http://x"))


@pytest.fixture(autouse=True)
def keys(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "GEMINI_API_KEY", "g-secret-key"); monkeypatch.setattr(s, "OPENROUTER_API_KEY", "or-secret-key")
    monkeypatch.setattr(s, "GEMINI_THINKING_LEVEL", "low")


OK = {"candidates": [{"content": {"parts": [{"text": '{"a":1}'}]}}], "usageMetadata": {"promptTokenCount": 3, "candidatesTokenCount": 2}}
REQ = LLMRequest(system="s", prompt="p", json_mode=True, max_tokens=100)


def test_gemini_success_adds_thinking_headroom(monkeypatch):
    seen = []
    monkeypatch.setattr(httpx, "post", lambda url, **kw: (seen.append(kw["json"]), resp(200, OK))[1])
    r = GeminiProvider().generate(REQ, "gemini-3.8-flash")
    assert r.text == '{"a":1}' and r.prompt_tokens == 3
    cfg = seen[0]["generationConfig"]
    assert cfg["maxOutputTokens"] == 100 + get_settings().GEMINI_THINKING_HEADROOM
    assert cfg["thinkingConfig"] == {"thinkingLevel": "low"} and cfg["responseMimeType"] == "application/json"


def test_gemini_drops_rejected_optional_params(monkeypatch):
    seen = []
    def post(url, **kw):
        seen.append(kw["json"]["generationConfig"])
        return resp(400, {"error": {"message": "bad thinking"}}) if "thinkingConfig" in seen[-1] else resp(200, OK)
    monkeypatch.setattr(httpx, "post", post)
    assert GeminiProvider().generate(REQ, "gemini-3.5-flash-lite").text
    assert len(seen) == 2 and "thinkingConfig" not in seen[1]


def test_gemini_no_thinking_params_for_older_models(monkeypatch):
    seen = []
    monkeypatch.setattr(httpx, "post", lambda url, **kw: (seen.append(kw["json"]["generationConfig"]), resp(200, OK))[1])
    GeminiProvider().generate(REQ, "gemini-2.5-flash")
    assert "thinkingConfig" not in seen[0] and seen[0]["maxOutputTokens"] == 100


@pytest.mark.parametrize("status,exc", [(429, RateLimitError), (401, ProviderAuthError), (403, ProviderAuthError), (404, ModelUnavailableError), (503, TransientProviderError)])
def test_gemini_error_mapping_and_no_key_leak(monkeypatch, status, exc):
    monkeypatch.setattr(httpx, "post", lambda url, **kw: resp(status, {"error": {"message": "problem with key g-secret-key here"}}))
    with pytest.raises(exc) as e:
        GeminiProvider().generate(LLMRequest(system="s", prompt="p", json_mode=False), "gemini-3.8-flash")
    assert "g-secret-key" not in str(e.value) and "problem" in str(e.value)


def test_gemini_empty_text_is_transient(monkeypatch):
    monkeypatch.setattr(httpx, "post", lambda url, **kw: resp(200, {"candidates": [{"content": {"parts": [{"text": "  "}]}, "finishReason": "MAX_TOKENS"}]}))
    with pytest.raises(TransientProviderError):
        GeminiProvider().generate(REQ, "gemini-3.8-flash")


def test_gemini_network_error_is_transient(monkeypatch):
    def boom(url, **kw): raise httpx.ReadTimeout("t")
    monkeypatch.setattr(httpx, "post", boom)
    with pytest.raises(TransientProviderError):
        GeminiProvider().generate(REQ, "gemini-3.8-flash")


OR_OK = {"choices": [{"message": {"content": '{"a":1}'}}], "usage": {"prompt_tokens": 4, "completion_tokens": 2}}


def test_openrouter_retries_without_response_format(monkeypatch):
    seen = []
    def post(url, **kw):
        seen.append(kw["json"])
        return resp(400, {"error": {"message": "response_format unsupported"}}) if "response_format" in kw["json"] else resp(200, OR_OK)
    monkeypatch.setattr(httpx, "post", post)
    assert OpenRouterProvider().generate(REQ, "google/gemma-4-31b-it:free").text == '{"a":1}'
    assert len(seen) == 2 and "response_format" not in seen[1]


def test_openrouter_refuses_paid_model_and_maps_errors(monkeypatch):
    with pytest.raises(ModelUnavailableError):
        OpenRouterProvider().generate(REQ, "openai/gpt-4o")
    monkeypatch.setattr(httpx, "post", lambda url, **kw: resp(429, {"error": {"message": "slow down or-secret-key"}}))
    with pytest.raises(RateLimitError) as e:
        OpenRouterProvider().generate(REQ, "google/gemma-4-31b-it:free")
    assert "or-secret-key" not in str(e.value)
    monkeypatch.setattr(httpx, "post", lambda url, **kw: resp(200, {"choices": [{"message": {"content": None}}]}))
    with pytest.raises(TransientProviderError):
        OpenRouterProvider().generate(REQ, "google/gemma-4-31b-it:free")


def test_env_override_detection(tmp_path, monkeypatch):
    from app.core.config import env_override_warnings
    (tmp_path / ".env").write_text("AI_MOCK_MODE=false\nGEMINI_API_KEY=abc\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("AI_MOCK_MODE", "true"); monkeypatch.setenv("GEMINI_API_KEY", "different")
    w = env_override_warnings()
    assert any(x.startswith("AI_MOCK_MODE") and "'false'" in x for x in w)
    assert not any("different" in x or "abc" in x for x in w)  # secrets never printed


def test_storage_headers_for_new_and_legacy_supabase_keys(monkeypatch):
    from app.services.storage import SupabaseStorage
    s = get_settings()
    monkeypatch.setattr(s, "SUPABASE_URL", "https://x.supabase.co")
    monkeypatch.setattr(s, "SUPABASE_SERVICE_ROLE_KEY", "sb_secret_abc")
    assert SupabaseStorage().headers == {"apikey": "sb_secret_abc"}          # no Bearer for non-JWT keys
    monkeypatch.setattr(s, "SUPABASE_SERVICE_ROLE_KEY", "eyJlegacy.jwt.key")
    h = SupabaseStorage().headers
    assert h["Authorization"] == "Bearer eyJlegacy.jwt.key" and h["apikey"] == "eyJlegacy.jwt.key"


def test_es256_token_validated_through_jwks(monkeypatch):
    """Simulates a Supabase project with asymmetric (ES256) signing keys; the JWKS client is faked locally."""
    import time, jwt
    from cryptography.hazmat.primitives.asymmetric import ec
    from fastapi import HTTPException
    from app.core import security
    s = get_settings()
    monkeypatch.setattr(s, "AUTH_MODE", "supabase"); monkeypatch.setattr(s, "SUPABASE_URL", "https://x.supabase.co"); monkeypatch.setattr(s, "SUPABASE_JWT_SECRET", "")
    priv = ec.generate_private_key(ec.SECP256R1())
    class FakeClient:
        def get_signing_key_from_jwt(self, t):
            class K: key = priv.public_key()
            return K()
    monkeypatch.setattr(security, "_jwks_client", lambda url: FakeClient())
    now = int(time.time())
    tok = jwt.encode({"sub": "u1", "aud": "authenticated", "exp": now + 60}, priv, algorithm="ES256", headers={"kid": "k"})
    assert security.decode_token(tok)["sub"] == "u1"
    bad = jwt.encode({"sub": "u1", "aud": "authenticated", "exp": now + 60}, ec.generate_private_key(ec.SECP256R1()), algorithm="ES256", headers={"kid": "k"})
    with pytest.raises(HTTPException) as e:
        security.decode_token(bad)
    assert e.value.status_code == 401
    expired = jwt.encode({"sub": "u1", "aud": "authenticated", "exp": now - 10}, priv, algorithm="ES256", headers={"kid": "k"})
    with pytest.raises(HTTPException):
        security.decode_token(expired)


def test_blank_dev_secret_falls_back_and_dev_login_works(monkeypatch):
    from app.core.config import Settings
    assert Settings(DEV_AUTH_SECRET="").DEV_AUTH_SECRET
    assert Settings(DEV_AUTH_SECRET="   ").DEV_AUTH_SECRET
    assert Settings(DEV_AUTH_SECRET="abc").DEV_AUTH_SECRET == "abc"
    monkeypatch.setattr(get_settings(), "DEV_AUTH_SECRET", Settings(DEV_AUTH_SECRET="").DEV_AUTH_SECRET)
    from app.core.security import make_dev_token
    assert make_dev_token("u", "a@b.c").count(".") == 2


class _FakeProv:
    is_mock = False
    def __init__(self, name, behaviour): self.name = name; self.behaviour = behaviour; self.calls = []
    def is_configured(self): return True
    def generate(self, req, model):
        self.calls.append(model)
        r = self.behaviour(model)
        if isinstance(r, Exception): raise r
        from app.ai_providers.base import LLMResponse
        return LLMResponse(text=r, provider=self.name, model=model, prompt_tokens=1, completion_tokens=1)


def _cfg(heavy, light): return {"rpm": 1000, "daily": 10**9, "models": {"heavy": heavy, "light": light}, "priority": 1, "enabled": True}


def test_heavy_tier_degrades_to_light_model_when_heavy_is_overloaded(monkeypatch):
    from app.ai_providers.manager import manager
    monkeypatch.setattr(get_settings(), "AI_MOCK_MODE", False)
    g = _FakeProv("gemini", lambda m: TransientProviderError("503 high demand") if m == "heavy-m" else "ok-from-light")
    o = _FakeProv("openrouter", lambda m: RateLimitError("429 upstream", retry_after=1))
    monkeypatch.setattr(manager, "chain", lambda tier: [(g, "heavy-m", _cfg("heavy-m", "light-m")), (o, "or-heavy", _cfg("or-heavy", "or-light"))])
    monkeypatch.setattr(manager, "_log", lambda *a, **k: None)
    monkeypatch.setattr("time.sleep", lambda s: None)
    manager.reset()
    r = manager.generate(LLMRequest(system="s", prompt="p", tier="heavy", json_mode=False))
    assert r.text == "ok-from-light" and r.model == "light-m"
    assert g.calls == ["heavy-m", "heavy-m", "light-m"]    # one retry on 503, then the light model
    manager.reset()


def test_light_tier_has_no_degradation_and_timeouts_are_not_retried(monkeypatch):
    from app.ai_providers.base import AllProvidersUnavailable
    from app.ai_providers.manager import manager
    monkeypatch.setattr(get_settings(), "AI_MOCK_MODE", False)
    def timeout(m):
        e = TransientProviderError("timeout"); e.retryable = False; return e
    g = _FakeProv("gemini", timeout)
    monkeypatch.setattr(manager, "chain", lambda tier: [(g, "light-m", _cfg("heavy-m", "light-m"))])
    monkeypatch.setattr(manager, "_log", lambda *a, **k: None)
    manager.reset()
    with pytest.raises(AllProvidersUnavailable):
        manager.generate(LLMRequest(system="s", prompt="p", tier="light", json_mode=False))
    assert g.calls == ["light-m"]
    manager.reset()


def test_timeout_marks_error_non_retryable(monkeypatch):
    def boom(url, **kw): raise httpx.ReadTimeout("t")
    monkeypatch.setattr(httpx, "post", boom)
    with pytest.raises(TransientProviderError) as e:
        GeminiProvider().generate(REQ, "gemini-3.8-flash")
    assert e.value.retryable is False
