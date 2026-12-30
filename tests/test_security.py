from fastapi.testclient import TestClient

import main


def setup_function():
    main._REQUESTS_BY_IP.clear()
    main._LAST_CLEANUP = main.time.monotonic()


def test_rate_limit_returns_429_after_threshold():
    client = TestClient(main.app)
    for _ in range(20):
        response = client.post("/chat", json={"message": "hola"})
        assert response.status_code == 200
    limited = client.post("/chat", json={"message": "hola"})
    assert limited.status_code == 429
    assert limited.json()["error"] == "rate_limit"
    assert limited.headers.get("Retry-After")
    assert limited.json()["retry_after"] == int(limited.headers["Retry-After"])


def test_cors_blocks_unknown_origin():
    client = TestClient(main.app)
    response = client.options(
        "/chat",
        headers={
            "Origin": "http://evil.com",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Content-Type",
        },
    )
    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


def test_chat_rejects_null_bytes():
    client = TestClient(main.app)
    response = client.post("/chat", json={"message": "hola\u0000mundo"})
    assert response.status_code == 422


def test_chat_rejects_non_string_message():
    client = TestClient(main.app)
    response = client.post("/chat", json={"message": 123})
    assert response.status_code == 422


def test_chat_rejects_message_over_12000_chars():
    client = TestClient(main.app)
    response = client.post("/chat", json={"message": "x" * 12001})
    assert response.status_code == 422


def test_rate_limit_uses_forwarded_client_ip():
    client = TestClient(main.app)
    ip_a = {"X-Forwarded-For": "198.51.100.11"}
    ip_b = {"X-Forwarded-For": "198.51.100.12"}
    for _ in range(20):
        assert client.post("/chat", headers=ip_a, json={"message": "hola"}).status_code == 200
    assert client.post("/chat", headers=ip_a, json={"message": "hola"}).status_code == 429
    assert client.post("/chat", headers=ip_b, json={"message": "hola"}).status_code == 200


def test_get_and_post_rate_limits_are_independent():
    client = TestClient(main.app)
    headers = {"X-Forwarded-For": "198.51.100.88"}
    for _ in range(60):
        assert client.get("/health", headers=headers).status_code == 200
    for _ in range(20):
        assert client.post("/chat", headers=headers, json={"message": "hola"}).status_code == 200
    limited_get = client.get("/health", headers=headers)
    assert limited_get.status_code == 429
    assert limited_get.json()["error"] == "rate_limit"
    assert limited_get.headers.get("Retry-After")
    assert limited_get.json()["retry_after"] == int(limited_get.headers["Retry-After"])
    limited_post = client.post("/chat", headers=headers, json={"message": "hola"})
    assert limited_post.status_code == 429
    assert limited_post.headers.get("Retry-After")


def test_groq_proxy_uses_transient_key_and_pins_model(monkeypatch):
    captured = {}

    class FakeResponse:
        status_code = 200
        headers = {}

        @staticmethod
        def json():
            return {
                "choices": [{"message": {"content": "Respuesta de prueba de H27."}}],
                "usage": {"total_tokens": 42},
            }

    class FakeAsyncClient:
        def __init__(self, **kwargs):
            captured["timeout"] = kwargs["timeout"]

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers, json):
            captured["url"] = url
            captured["headers"] = headers
            captured["body"] = json
            return FakeResponse()

    monkeypatch.setattr(main.httpx, "AsyncClient", FakeAsyncClient)
    client = TestClient(main.app)
    response = client.post(
        "/llm/chat",
        headers={"X-Groq-API-Key": "gsk_" + "a" * 40},
        json={"messages": [
            {"role": "system", "content": "Eres H27."},
            {"role": "user", "content": "Hola."},
        ]},
    )
    assert response.status_code == 200
    assert response.json()["answer"] == "Respuesta de prueba de H27."
    assert response.json()["model"] == "openai/gpt-oss-120b"
    assert captured["url"] == "https://api.groq.com/openai/v1/chat/completions"
    assert captured["headers"]["Authorization"].startswith("Bearer gsk_")
    assert captured["body"]["reasoning_effort"] == "high"
    assert captured["body"]["max_completion_tokens"] == 2048
    assert captured["body"]["include_reasoning"] is False
    assert "gsk_" not in response.text


def test_groq_proxy_rejects_invalid_key_before_upstream():
    client = TestClient(main.app)
    response = client.post(
        "/llm/chat",
        headers={"X-Groq-API-Key": "not-a-real-key"},
        json={"messages": [{"role": "user", "content": "Hola"}]},
    )
    assert response.status_code == 401
    assert response.json()["detail"]["error"] == "invalid_api_key_format"


def test_groq_proxy_rejects_oversized_or_invalid_messages():
    client = TestClient(main.app)
    response = client.post(
        "/llm/chat",
        headers={"X-Groq-API-Key": "gsk_" + "a" * 40},
        json={"messages": [{"role": "tool", "content": "No permitido"}]},
    )
    assert response.status_code == 422


def test_chat_exposes_bounded_context_for_llm_without_key_material():
    client = TestClient(main.app)
    response = client.post("/chat", json={"message": "Hola"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["engine"] == "python-research-orchestrator"
    assert payload["llm_provider"] == "Groq"
    assert payload["llm_model"] == "openai/gpt-oss-120b"
    assert payload["llm_context"]["intent"] == "SALUDO"
    assert payload["llm_context"]["research_status"] == "skipped"
    assert payload["llm_context"]["sources"] == []
    assert "api_key" not in payload and "key" not in payload


def test_health_reports_hybrid_architecture_without_server_stored_model_key():
    client = TestClient(main.app)
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["engine"] == "python-research-orchestrator"
    assert payload["server_side_model_providers"] == 1
    assert payload["llm_provider"] == "Groq"
    assert payload["llm_model"] == "openai/gpt-oss-120b"
    assert payload["llm_key_source"] == "user-supplied-per-request"
    assert payload["llm_key_persisted"] is False
    assert payload["client_llm_api_key_required"] is True
    assert "GROQ_API_KEY" not in payload


def test_llm_proxy_has_its_own_rate_limit(monkeypatch):
    client = TestClient(main.app)
    key = {"X-Groq-API-Key": "invalid-but-rate-limited"}
    body = {"messages": [{"role": "user", "content": "test"}]}
    for _ in range(10):
        response = client.post("/llm/chat", headers=key, json=body)
        assert response.status_code == 401
    limited = client.post("/llm/chat", headers=key, json=body)
    assert limited.status_code == 429
    assert limited.json()["error"] == "rate_limit"


def test_chat_returns_research_evidence_packet_for_model(monkeypatch):
    async def fake_search(query):
        return {
            "status": "ok",
            "provider": "test-provider",
            "tor_status": "disabled",
            "results": [{
                "url": "https://www.nih.gov/example-dna",
                "title": "DNA and hereditary information",
                "snippet": "DNA is the hereditary material in humans and almost all other organisms.",
            }],
        }

    monkeypatch.setattr(main, "buscar", fake_search)
    client = TestClient(main.app)
    response = client.post("/chat", json={"message": "¿Qué es el ADN?"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["intent"] == "CONSULTA"
    assert payload["llm_context"]["research_status"] == "ok"
    assert payload["llm_context"]["research_provider"] == "test-provider"
    assert payload["llm_context"]["sources"][0]["url"] == "https://www.nih.gov/example-dna"
    assert payload["source_links"][0]["title"] == "DNA and hereditary information"
    assert len(payload["llm_context"]["sources"]) <= 8
    assert len(payload["llm_context"]["claims"]) <= 12


def test_groq_proxy_rejects_total_prompt_over_limit():
    client = TestClient(main.app)
    response = client.post(
        "/llm/chat",
        headers={"X-Groq-API-Key": "gsk_" + "a" * 40},
        json={"messages": [
            {"role": "user", "content": "x" * 12000},
            {"role": "assistant", "content": "y" * 12000},
            {"role": "user", "content": "z" * 12000},
            {"role": "assistant", "content": "w" * 12000},
        ]},
    )
    assert response.status_code == 422


def test_cors_allows_android_webview_origins():
    client = TestClient(main.app)
    for origin in ("https://localhost", "capacitor://localhost"):
        response = client.options(
            "/chat",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type,x-groq-api-key",
            },
        )
        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == origin
