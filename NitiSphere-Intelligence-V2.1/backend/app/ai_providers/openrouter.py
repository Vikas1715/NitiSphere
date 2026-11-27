import httpx

from app.ai_providers.base import (AIProvider, LLMRequest, LLMResponse, ModelUnavailableError, ProviderAuthError,
                                   RateLimitError, TransientProviderError)
from app.ai_providers.http_errors import api_message
from app.core.config import get_settings


class OpenRouterProvider(AIProvider):
    name = "openrouter"
    URL = "https://openrouter.ai/api/v1/chat/completions"

    def is_configured(self) -> bool:
        return bool(get_settings().OPENROUTER_API_KEY)

    def default_models(self) -> dict:
        s = get_settings()
        return {"heavy": s.OPENROUTER_MODEL_HEAVY, "light": s.OPENROUTER_MODEL_LIGHT}

    def generate(self, req: LLMRequest, model: str) -> LLMResponse:
        s = get_settings()
        # Guard: never silently use a paid model.
        if not model.endswith(":free") and not s.ALLOW_PAID_MODELS:
            raise ModelUnavailableError(f"Model '{model}' is not a free model and ALLOW_PAID_MODELS is false")
        def call(json_mode: bool) -> httpx.Response:
            body = {"model": model, "temperature": req.temperature, "max_tokens": req.max_tokens,
                    "messages": [{"role": "system", "content": req.system}, {"role": "user", "content": req.prompt}]}
            if json_mode:
                body["response_format"] = {"type": "json_object"}
            try:
                return httpx.post(self.URL, json=body, timeout=s.OPENROUTER_TIMEOUT_SECONDS, headers={
                    "Authorization": f"Bearer {s.OPENROUTER_API_KEY}", "Content-Type": "application/json",
                    "X-Title": "NitiSphere Intelligence"})
            except httpx.HTTPError as e:
                err = TransientProviderError(f"Network error contacting OpenRouter ({type(e).__name__})")
            if isinstance(e, httpx.TimeoutException):
                err.retryable = False   # the model is overloaded or slow: move on to the next candidate instead of waiting again
            raise err
        r = call(req.json_mode)
        if r.status_code == 400 and req.json_mode:   # some free models do not support response_format: retry without it
            r = call(False)                          # (the prompt already demands JSON and the output is validated)
        detail = api_message(r, (s.OPENROUTER_API_KEY,)) if r.status_code >= 300 else ""
        if r.status_code == 429:
            ra = r.headers.get("retry-after")
            raise RateLimitError(f"OpenRouter free-model rate limit reached: {detail}", retry_after=float(ra) if ra and ra.isdigit() else 60)
        if r.status_code == 402:
            raise RateLimitError(f"OpenRouter reports insufficient credits/quota: {detail}", retry_after=3600)
        if r.status_code in (401, 403):
            raise ProviderAuthError(f"OpenRouter rejected the API key or access ({r.status_code}): {detail}")
        if r.status_code in (400, 404):
            raise ModelUnavailableError(f"OpenRouter model '{model}' unavailable or request rejected ({r.status_code}): {detail}")
        if r.status_code >= 500 or r.status_code >= 300:
            raise TransientProviderError(f"OpenRouter error {r.status_code}: {detail}")
        data = r.json()
        try:
            text = data["choices"][0]["message"]["content"] or ""
        except Exception:
            err = (data.get("error") or {}).get("message", "") if isinstance(data, dict) else ""
            raise TransientProviderError(f"OpenRouter returned an empty response {err[:150]}".strip())
        if not text.strip():
            raise TransientProviderError("OpenRouter returned empty text")
        u = data.get("usage", {})
        return LLMResponse(text=text, provider=self.name, model=model,
                           prompt_tokens=u.get("prompt_tokens"), completion_tokens=u.get("completion_tokens"))
