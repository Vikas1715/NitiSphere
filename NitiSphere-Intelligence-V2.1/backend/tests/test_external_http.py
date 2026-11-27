import httpx
import pytest

from app.services import external_research as er


def _resp(code, url="https://en.wikipedia.org/w/api.php", **kw):
    return httpx.Response(code, request=httpx.Request("GET", url), **kw)


def test_retries_then_succeeds_on_429(monkeypatch):
    calls = []
    def fake(url, **kw):
        calls.append(1)
        return _resp(429, headers={"Retry-After": "0"}) if len(calls) < 3 else _resp(200, json={"ok": 1})
    monkeypatch.setattr(er.httpx, "get", fake); monkeypatch.setattr(er.time, "sleep", lambda s: None)
    assert er._get("https://en.wikipedia.org/w/api.php").json() == {"ok": 1} and len(calls) == 3


def test_403_is_not_retried_and_reports_status(monkeypatch, caplog):
    calls = []
    monkeypatch.setattr(er.httpx, "get", lambda url, **kw: (calls.append(1), _resp(403, text="Please set a user-agent"))[1])
    with pytest.raises(httpx.HTTPStatusError) as ei:
        er._get("https://en.wikipedia.org/w/api.php")
    assert len(calls) == 1 and er.describe_error(ei.value) == "HTTP 403 from en.wikipedia.org"
    assert "user-agent" in caplog.text


def test_network_errors_exhaust_retries_and_raise(monkeypatch):
    calls = []
    def boom(url, **kw):
        calls.append(1); raise httpx.ConnectTimeout("t")
    monkeypatch.setattr(er.httpx, "get", boom); monkeypatch.setattr(er.time, "sleep", lambda s: None)
    with pytest.raises(httpx.ConnectTimeout) as ei:
        er._get("https://x.org")
    assert len(calls) == 3 and er.describe_error(ei.value) == "timed out"


def test_api_key_never_logged(monkeypatch, caplog):
    monkeypatch.setattr(er.httpx, "get", lambda url, **kw: _resp(401, url="https://api.search.brave.com/x", text="bad token"))
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "BRAVE_SEARCH_API_KEY", "SECRET123")
    with pytest.raises(httpx.HTTPStatusError):
        er._get("https://api.search.brave.com/x", headers={"X-Subscription-Token": "SECRET123"})
    assert "SECRET123" not in caplog.text


def test_brave_failure_falls_back_to_wikipedia_and_is_logged(monkeypatch, caplog):
    from app.core.config import get_settings
    s = get_settings()
    monkeypatch.setattr(s, "EXTERNAL_SEARCH_PROVIDER", "brave"); monkeypatch.setattr(s, "BRAVE_SEARCH_API_KEY", "k")
    monkeypatch.setattr(er, "_brave", lambda q, n: (_ for _ in ()).throw(RuntimeError("down")))
    monkeypatch.setattr(er, "_wikipedia", lambda q, n: [{"title": "T", "url": "u", "snippet": "s", "org": "Wikipedia (general reference)", "date": ""}])
    assert er.search("q")[0]["org"].startswith("Wikipedia") and "falling back" in caplog.text
