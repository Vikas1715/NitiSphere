import httpx

from app.ai_providers.base import (AIProvider, LLMRequest, LLMResponse, ModelUnavailableError, ProviderAuthError,
                                   RateLimitError, TransientProviderError)
from app.ai_providers.http_errors import api_message
from app.core.config import get_settings


class GeminiProvider(AIProvider):
    name = "gemini"
    BASE = "https://generativelanguage.googleapis.com/v1beta"

    def is_configured(self) -> bool:
        return bool(get_settings().GEMINI_API_KEY)

    def default_models(self) -> dict:
        s = get_settings()
        return {"heavy": s.GEMINI_MODEL_HEAVY, "light": s.GEMINI_MODEL_LIGHT}

    def _post(self, model: str, body: dict) -> httpx.Response:
        s = get_settings()
        try:
            return httpx.post(f"{self.BASE}/models/{model}:generateContent", json=body, timeout=s.GEMINI_TIMEOUT_SECONDS,
                              headers={"x-goog-api-key": s.GEMINI_API_KEY, "Content-Type": "application/json"})
        except httpx.HTTPError as e:
            err = TransientProviderError(f"Network error contacting Gemini ({type(e).__name__})")
            if isinstance(e, httpx.TimeoutException):
                err.retryable = False   # the model is overloaded or slow: move on to the next candidate instead of waiting again
            raise err

    def generate(self, req: LLMRequest, model: str) -> LLMResponse:
        s = get_settings()
        thinking = model.startswith("gemini-3") and bool(s.GEMINI_THINKING_LEVEL)
        # Gemini 3.x models "think" before answering and thinking tokens count against maxOutputTokens, so leave headroom
        # (otherwise JSON can be cut off). Optional parameters are dropped one at a time if the API rejects them (HTTP 400).
        variants = [dict(thinking=thinking, mime=req.json_mode)]
        if thinking:
            variants.append(dict(thinking=False, mime=req.json_mode))
        if req.json_mode:
            variants.append(dict(thinking=False, mime=False))
        r = None
        for v in variants:
            gen_cfg = {"temperature": req.temperature,
                       "maxOutputTokens": req.max_tokens + (s.GEMINI_THINKING_HEADROOM if model.startswith("gemini-3") else 0)}
            if v["mime"]:
                gen_cfg["responseMimeType"] = "application/json"
            if v["thinking"]:
                gen_cfg["thinkingConfig"] = {"thinkingLevel": s.GEMINI_THINKING_LEVEL}
            body = {"systemInstruction": {"parts": [{"text": req.system}]},
                    "contents": [{"role": "user", "parts": [{"text": req.prompt}]}], "generationConfig": gen_cfg}
            r = self._post(model, body)
            if r.status_code != 400:
                break
        assert r is not None
        detail = api_message(r, (s.GEMINI_API_KEY,)) if r.status_code >= 300 else ""
        if r.status_code == 429:
            raise RateLimitError(f"Gemini free-tier quota or rate limit reached: {detail}", retry_after=60)
        if r.status_code in (401, 403):
            raise ProviderAuthError(f"Gemini rejected the API key or access ({r.status_code}): {detail}")
        if r.status_code in (400, 404):
            raise ModelUnavailableError(f"Gemini model '{model}' unavailable or request rejected ({r.status_code}): {detail}")
        if r.status_code >= 500:
            raise TransientProviderError(f"Gemini server error {r.status_code}: {detail}")
        if r.status_code >= 300:
            raise TransientProviderError(f"Gemini error {r.status_code}: {detail}")
        data = r.json()
        try:
            cand = data["candidates"][0]
            text = "".join(p.get("text", "") for p in cand["content"]["parts"] if not p.get("thought"))
        except Exception:
            reason = (data.get("promptFeedback") or {}).get("blockReason") or ((data.get("candidates") or [{}])[0].get("finishReason"))
            raise TransientProviderError(f"Gemini returned an empty or blocked response ({reason or 'no reason given'})")
        if not text.strip():
            raise TransientProviderError(f"Gemini returned no text (finishReason={cand.get('finishReason')}); thinking may have used the token budget")
        u = data.get("usageMetadata", {})
        return LLMResponse(text=text, provider=self.name, model=model,
                           prompt_tokens=u.get("promptTokenCount"), completion_tokens=u.get("candidatesTokenCount"))
