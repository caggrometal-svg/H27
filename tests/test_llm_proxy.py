import asyncio

import main


class FakeResponse:
    def __init__(self, status_code, payload=None, headers=None):
        self.status_code = status_code
        self._payload = payload or {}
        self.headers = headers or {}

    def json(self):
        return self._payload


class FakeClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = 0

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def post(self, *args, **kwargs):
        self.calls += 1
        return self.responses.pop(0)


def test_groq_retries_transient_503_then_succeeds(monkeypatch):
    class FakeRedis:
        async def eval(self, script, numkeys, key, ttl):
            return 1

    monkeypatch.setattr(main, "redis_client", FakeRedis())
    fake = FakeClient([
        FakeResponse(503),
        FakeResponse(200, {"choices": [{"message": {"content": "Respuesta correcta"}}]}),
    ])
    monkeypatch.setattr(main.httpx, "AsyncClient", lambda **kwargs: fake)

    async def no_sleep(_delay):
        return None

    monkeypatch.setattr(main.asyncio, "sleep", no_sleep)
    from fastapi.testclient import TestClient
    response = TestClient(main.app).post(
        "/llm/chat",
        headers={"X-Groq-API-Key": "gsk_" + "a" * 32},
        json={"messages": [{"role": "user", "content": "Hola"}]},
    )
    assert response.status_code == 200
    assert response.json()["answer"] == "Respuesta correcta"
    assert fake.calls == 2


def test_groq_does_not_retry_invalid_credentials(monkeypatch):
    class FakeRedis:
        async def eval(self, script, numkeys, key, ttl):
            return 1

    monkeypatch.setattr(main, "redis_client", FakeRedis())
    fake = FakeClient([FakeResponse(401)])
    monkeypatch.setattr(main.httpx, "AsyncClient", lambda **kwargs: fake)
    from fastapi.testclient import TestClient
    response = TestClient(main.app).post(
        "/llm/chat",
        headers={"X-Groq-API-Key": "gsk_" + "b" * 32},
        json={"messages": [{"role": "user", "content": "Hola"}]},
    )
    assert response.status_code == 401
    assert response.json()["detail"]["error"] == "provider_key_rejected"
    assert fake.calls == 1
