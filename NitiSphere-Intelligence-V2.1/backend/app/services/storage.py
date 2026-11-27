"""File storage: Supabase Storage (private bucket) or local disk for development."""
import re
from pathlib import Path

import httpx

from app.core.config import get_settings


def safe_name(name: str) -> str:
    base = Path(name).name
    return re.sub(r"[^A-Za-z0-9._-]+", "_", base)[:120] or "file"


class LocalStorage:
    def __init__(self):
        self.root = Path(get_settings().LOCAL_STORAGE_DIR).resolve()

    def _p(self, path: str) -> Path:
        p = (self.root / path).resolve()
        if self.root not in p.parents and p != self.root:
            raise ValueError("Invalid storage path")
        return p

    def put(self, path: str, data: bytes, content_type: str = "application/octet-stream") -> None:
        p = self._p(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def get(self, path: str) -> bytes:
        return self._p(path).read_bytes()

    def delete(self, path: str) -> None:
        try:
            self._p(path).unlink(missing_ok=True)
        except Exception:
            pass

    def signed_url(self, path: str, ttl: int) -> str | None:
        return None  # served through the authenticated backend download endpoint


class SupabaseStorage:
    def __init__(self):
        s = get_settings()
        self.base = f"{s.SUPABASE_URL.rstrip('/')}/storage/v1"
        self.bucket = s.SUPABASE_STORAGE_BUCKET
        key = s.SUPABASE_SERVICE_ROLE_KEY
        # New-style keys (sb_secret_...) are not JWTs: Supabase says to send them in the `apikey` header only, never as a
        # Bearer token. Legacy service_role keys (eyJ... JWTs) are sent in both headers as before.
        self.headers = {"apikey": key} if key.startswith("sb_") else {"Authorization": f"Bearer {key}", "apikey": key}

    def put(self, path: str, data: bytes, content_type: str = "application/octet-stream") -> None:
        r = httpx.post(f"{self.base}/object/{self.bucket}/{path}", content=data, timeout=120,
                       headers={**self.headers, "Content-Type": content_type, "x-upsert": "true"})
        if r.status_code >= 300:
            raise RuntimeError(f"Storage upload failed ({r.status_code})")

    def get(self, path: str) -> bytes:
        r = httpx.get(f"{self.base}/object/{self.bucket}/{path}", headers=self.headers, timeout=120)
        if r.status_code >= 300:
            raise RuntimeError(f"Storage download failed ({r.status_code})")
        return r.content

    def delete(self, path: str) -> None:
        try:
            httpx.request("DELETE", f"{self.base}/object/{self.bucket}", headers=self.headers, timeout=30,
                          json={"prefixes": [path]})
        except Exception:
            pass

    def signed_url(self, path: str, ttl: int) -> str | None:
        r = httpx.post(f"{self.base}/object/sign/{self.bucket}/{path}", headers=self.headers, timeout=30,
                       json={"expiresIn": ttl})
        if r.status_code >= 300:
            return None
        return f"{get_settings().SUPABASE_URL.rstrip('/')}/storage/v1{r.json()['signedURL']}"


_instance = None


def get_storage():
    global _instance
    if _instance is None:
        _instance = SupabaseStorage() if get_settings().STORAGE_BACKEND == "supabase" else LocalStorage()
    return _instance


def reset_storage():
    global _instance
    _instance = None
