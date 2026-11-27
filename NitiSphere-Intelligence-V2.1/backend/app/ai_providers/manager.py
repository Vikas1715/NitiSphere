"""AI Provider Manager: provider chain, per-provider limits, fallback, usage logging."""
import json
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Type, TypeVar

from pydantic import BaseModel, ValidationError
from sqlalchemy import func

from app.ai_providers.base import (AIProvider, AllProvidersUnavailable, InvalidModelOutput, LLMRequest, LLMResponse,
                                   ModelUnavailableError, ProviderAuthError, ProviderError, RateLimitError)
from app.ai_providers.gemini import GeminiProvider
from app.ai_providers.mock import MockProvider
from app.ai_providers.openrouter import OpenRouterProvider
from app.core.config import get_settings
from app.database.session import SessionLocal
from app.models import ProviderConfig, UsageRecord

T = TypeVar("T", bound=BaseModel)

REGISTRY: dict[str, AIProvider] = {p.name: p for p in (GeminiProvider(), OpenRouterProvider(), MockProvider())}
# To add a provider (e.g. Groq): implement AIProvider, add it here, add env keys in config.py.


class ProviderManager:
    def __init__(self):
        self._lock = threading.Lock()
        self._recent: dict[str, list[float]] = {}
        self._cooldown: dict[str, float] = {}
        self._last_error: dict[str, tuple[str, str]] = {}

    # ---------- configuration ----------
    def _effective_config(self) -> dict[str, dict]:
        s = get_settings()
        defaults = {
            "gemini": dict(enabled=True, priority=1 if s.PRIMARY_PROVIDER == "gemini" else (2 if s.FALLBACK_PROVIDER == "gemini" else 9),
                           rpm=s.GEMINI_RPM, daily=s.GEMINI_DAILY_LIMIT),
            "openrouter": dict(enabled=True, priority=1 if s.PRIMARY_PROVIDER == "openrouter" else (2 if s.FALLBACK_PROVIDER == "openrouter" else 9),
                               rpm=s.OPENROUTER_RPM, daily=s.OPENROUTER_DAILY_LIMIT),
        }
        for n, c in defaults.items():
            c["models"] = REGISTRY[n].default_models()
        try:
            with SessionLocal() as db:
                for row in db.query(ProviderConfig).all():
                    c = defaults.get(row.name)
                    if not c:
                        continue
                    c["enabled"], c["priority"] = row.enabled, row.priority
                    if row.model_heavy:
                        c["models"]["heavy"] = row.model_heavy
                    if row.model_light:
                        c["models"]["light"] = row.model_light
                    if row.rpm_limit:
                        c["rpm"] = row.rpm_limit
                    if row.daily_limit:
                        c["daily"] = row.daily_limit
        except Exception:
            pass
        return defaults

    def chain(self, tier: str) -> list[tuple[AIProvider, str, dict]]:
        s = get_settings()
        if s.AI_MOCK_MODE:
            p = REGISTRY["mock"]
            return [(p, p.default_models()[tier], {"rpm": 10_000, "daily": 10_000_000})]
        cfg = self._effective_config()
        out = []
        for name, c in sorted(cfg.items(), key=lambda kv: kv[1]["priority"]):
            prov = REGISTRY[name]
            if c["enabled"] and prov.is_configured():
                out.append((prov, c["models"][tier], c))
        return out

    # ---------- limits ----------
    def _daily_used(self, provider: str) -> int:
        start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        with SessionLocal() as db:
            return db.query(func.count(UsageRecord.id)).filter(
                UsageRecord.provider == provider, UsageRecord.created_at >= start).scalar() or 0

    def _check_limits(self, name: str, c: dict) -> str | None:
        now = time.monotonic()
        if self._cooldown.get(name, 0) > now:
            return f"cooling down after a rate-limit response ({int(self._cooldown[name] - now)}s left)"
        with self._lock:
            recent = [t for t in self._recent.get(name, []) if now - t < 60]
            self._recent[name] = recent
            if len(recent) >= c["rpm"]:
                wait = 60 - (now - recent[0])
                if wait <= 20:  # short wait is acceptable; otherwise fall back
                    time.sleep(max(wait, 0))
                else:
                    return f"configured per-minute limit ({c['rpm']}) reached"
        if name != "mock" and self._daily_used(name) >= c["daily"]:
            return f"configured daily limit ({c['daily']}) reached"
        return None

    def _log(self, req: LLMRequest, provider: str, model: str, ok: bool, err: str, ms: int,
             resp: LLMResponse | None, mock: bool):
        try:
            with SessionLocal() as db:
                db.add(UsageRecord(provider=provider, model=model, task=req.task, project_id=req.project_id,
                                   user_id=req.user_id, success=ok, error=err[:500], latency_ms=ms, is_mock=mock,
                                   prompt_tokens=resp.prompt_tokens if resp else None,
                                   completion_tokens=resp.completion_tokens if resp else None))
                db.commit()
        except Exception:
            pass

    # ---------- generation ----------
    def generate(self, req: LLMRequest) -> LLMResponse:
        chain = self.chain(req.tier)
        if not chain:
            raise AllProvidersUnavailable(
                "No AI provider is configured. Add GEMINI_API_KEY and/or OPENROUTER_API_KEY on the server "
                "(or enable AI_MOCK_MODE for development). Your work has been saved; retry once a provider is available.")
        reasons = []
        candidates = list(chain)
        if req.tier == "heavy" and not get_settings().AI_MOCK_MODE:
            # Last resort: if a provider's heavy model is overloaded (e.g. HTTP 503) or rate-limited, try that provider's
            # light model rather than failing the whole run. The model actually used is stored in the usage log and run record.
            seen = {(p.name, m) for p, m, _ in candidates}
            for p, _, c in chain:
                lm = c["models"].get("light")
                if lm and (p.name, lm) not in seen:
                    candidates.append((p, lm, c)); seen.add((p.name, lm))
        for prov, model, c in candidates:
            name = prov.name
            skip = self._check_limits(name, c)
            if skip:
                reasons.append(f"{name}: {skip}")
                continue
            for attempt in range(2):
                t0 = time.monotonic()
                try:
                    with self._lock:
                        self._recent.setdefault(name, []).append(time.monotonic())
                    resp = prov.generate(req, model)
                    self._log(req, name, model, True, "", int((time.monotonic() - t0) * 1000), resp, prov.is_mock)
                    return resp
                except RateLimitError as e:
                    self._cooldown[name] = time.monotonic() + min(e.retry_after, 3600)
                    self._fail(req, name, model, t0, str(e), prov)
                    reasons.append(f"{name}: {e}")
                    break
                except ProviderAuthError as e:
                    self._cooldown[name] = time.monotonic() + 600
                    self._fail(req, name, model, t0, str(e), prov)
                    reasons.append(f"{name}: {e}")
                    break
                except ModelUnavailableError as e:
                    self._fail(req, name, model, t0, str(e), prov)
                    reasons.append(f"{name}: {e}")
                    break
                except ProviderError as e:
                    self._fail(req, name, model, t0, str(e), prov)
                    if attempt == 0 and e.retryable:
                        time.sleep(0 if prov.is_mock else 2)
                        continue
                    reasons.append(f"{name}: {e}")
                    break
        raise AllProvidersUnavailable(
            "All configured AI providers are currently unavailable or their free quotas are exhausted ("
            + "; ".join(reasons) + "). Your project and previous outputs are saved - please retry later.")

    def _fail(self, req, name, model, t0, msg, prov):
        self._last_error[name] = (msg, datetime.now(timezone.utc).isoformat())
        self._log(req, name, model, False, msg, int((time.monotonic() - t0) * 1000), None, prov.is_mock)

    def generate_json(self, req: LLMRequest, schema: Type[T]) -> tuple[T, LLMResponse]:
        last_err = ""
        for attempt in range(2):
            r = req
            if attempt == 1:
                r = LLMRequest(**{**req.__dict__, "prompt": req.prompt + "\n\nYour previous reply was not valid JSON for the required schema "
                                  f"({last_err[:300]}). Reply again with ONLY the corrected JSON object."})
            resp = self.generate(r)
            try:
                return schema.model_validate(parse_json(resp.text)), resp
            except (ValueError, ValidationError) as e:
                last_err = str(e)
        raise InvalidModelOutput(f"The AI provider returned output that could not be validated: {last_err[:200]}")

    # ---------- admin status ----------
    def status(self) -> list[dict]:
        s = get_settings()
        cfg = self._effective_config()
        now = time.monotonic()
        out = []
        for name in ("gemini", "openrouter"):
            c, prov = cfg[name], REGISTRY[name]
            cd = self._cooldown.get(name, 0)
            le = self._last_error.get(name)
            out.append({
                "name": name, "configured": prov.is_configured(), "enabled": c["enabled"], "priority": c["priority"],
                "model_heavy": c["models"]["heavy"], "model_light": c["models"]["light"],
                "rpm_limit": c["rpm"], "daily_limit": c["daily"], "used_today": self._daily_used(name),
                "state": ("mock_mode_active" if s.AI_MOCK_MODE else "unconfigured" if not prov.is_configured()
                          else "disabled" if not c["enabled"] else "cooling_down" if cd > now else "ready"),
                "cooldown_seconds": int(cd - now) if cd > now else 0,
                "last_error": le[0] if le else None, "last_error_at": le[1] if le else None})
        out.append({"name": "mock", "configured": True, "enabled": s.AI_MOCK_MODE, "priority": 0,
                    "model_heavy": "mock-heavy", "model_light": "mock-light", "rpm_limit": None, "daily_limit": None,
                    "used_today": self._daily_used("mock"), "state": "active (development only)" if s.AI_MOCK_MODE else "inactive",
                    "cooldown_seconds": 0, "last_error": None, "last_error_at": None})
        return out

    def reset(self):
        self._recent.clear(); self._cooldown.clear(); self._last_error.clear()


def parse_json(text: str):
    t = (text or "").strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t, flags=re.I)
    try:
        return json.loads(t)
    except ValueError:
        m = re.search(r"\{.*\}", t, re.S)
        if not m:
            raise ValueError("no JSON object found")
        return json.loads(m.group(0))


manager = ProviderManager()
