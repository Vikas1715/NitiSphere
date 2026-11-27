import os
import tempfile
import uuid

_tmp = tempfile.mkdtemp(prefix="ria-test-")
os.environ.update({
    "DATABASE_URL": f"sqlite:///{_tmp}/test.db", "AUTH_MODE": "dev", "ENVIRONMENT": "development",
    "STORAGE_BACKEND": "local", "LOCAL_STORAGE_DIR": f"{_tmp}/storage", "AI_MOCK_MODE": "true",
    "ADMIN_EMAILS": "admin@example.com", "DEV_AUTH_SECRET": "test-secret-0123456789-0123456789-abcdef",
    "EXTERNAL_SEARCH_PROVIDER": "none", "JOBS_INLINE": "true", "SMTP_HOST": "", "GEMINI_API_KEY": "", "OPENROUTER_API_KEY": "",
})

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.ai_providers.manager import manager  # noqa: E402
from app.ai_providers.mock import MockProvider  # noqa: E402
from app.core.ratelimit import reset_rate_limits  # noqa: E402
from app.core.security import make_dev_token  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def _reset():
    reset_rate_limits(); manager.reset(); MockProvider.fail_next = 0
    from app.core.config import get_settings
    get_settings().AI_MOCK_MODE = True
    yield


_FIXED_IDS: dict = {}


class User:
    def __init__(self, email, name=""):
        self.id, self.email = _FIXED_IDS.setdefault(email, str(uuid.uuid4())), email
        self.headers = {"Authorization": f"Bearer {make_dev_token(self.id, email, name)}"}


@pytest.fixture
def make_user(client):
    def _mk(prefix="user"):
        u = User(f"{prefix}-{uuid.uuid4().hex[:6]}@example.com", prefix.title())
        client.get("/api/me", headers=u.headers)  # provisions the profile
        return u
    return _mk


@pytest.fixture
def owner(make_user):
    return make_user("owner")


@pytest.fixture
def admin(client):
    u = User("admin@example.com", "Admin")
    client.get("/api/me", headers=u.headers)
    return u


@pytest.fixture
def project(client, owner):
    r = client.post("/api/projects", headers=owner.headers, json={
        "title": "Plastic packaging rules", "sector": "Environment", "issue": "Rising plastic packaging waste in cities"})
    assert r.status_code == 201, r.text
    return r.json()
