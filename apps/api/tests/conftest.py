import os
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="support-test-"))
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{(_TMP / 'test.db').as_posix()}"
os.environ["JWT_SECRET"] = "test-secret-for-unit-tests-only-0123456789"
os.environ["AUTO_CREATE_TABLES"] = "true"
os.environ["EMBEDDING_PROVIDER"] = "hash"
os.environ["RATE_LIMIT_DISABLED"] = "1"  # enabled explicitly in the rate-limit test
# Hermeticity (audit verification finding): a developer .env in the repo root is
# loaded by pydantic-settings (env_file=".env") and would point tests at Docker
# services (QDRANT_URL=http://qdrant:6333 → DNS retry stalls). Blank them here;
# environment variables take precedence over env_file values.
os.environ["QDRANT_URL"] = ""
os.environ["TEMPORAL_TARGET"] = ""
os.environ["REDIS_URL"] = ""
os.environ["PHOENIX_ENDPOINT"] = ""

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings

get_settings.cache_clear()

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


_counter = {"n": 0}


def register_org(client, name="Acme"):
    _counter["n"] += 1
    n = _counter["n"]
    resp = client.post("/auth/register", json={
        "email": f"owner{n}@example.com", "password": "correct-horse-battery",
        "display_name": f"Owner {n}", "organization_name": f"{name} {n}",
    })
    assert resp.status_code == 201, resp.text
    data = resp.json()
    return data, {"Authorization": f"Bearer {data['access_token']}"}


def make_kb_agent(client, headers, *, guide_title="Support Guide", guide_text):
    kb = client.post("/knowledge/bases", json={"name": "KB"}, headers=headers)
    assert kb.status_code == 201, kb.text
    kb_id = kb.json()["id"]
    doc = client.post(f"/knowledge/bases/{kb_id}/documents/text",
                      json={"title": guide_title, "text": guide_text}, headers=headers)
    assert doc.status_code == 201, doc.text
    assert doc.json()["status"] == "READY", doc.json()
    agent = client.post("/agents", json={"name": "Support Agent", "engine": "NATIVE"}, headers=headers)
    assert agent.status_code == 201, agent.text
    agent_id = agent.json()["id"]
    ver = client.post(f"/agents/{agent_id}/versions", json={
        "system_instructions": "You are a helpful support agent.",
        "knowledge_base_ids": [kb_id], "supported_languages": ["en", "bn"],
        "tone": "PROFESSIONAL",
    }, headers=headers)
    assert ver.status_code == 201, ver.text
    pub = client.post(f"/agents/{agent_id}/publish", headers=headers)
    assert pub.status_code == 200, pub.text
    return kb_id, agent_id
