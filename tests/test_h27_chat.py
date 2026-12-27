import main
from fastapi.testclient import TestClient


def test_greetings_are_not_researched():
    for phrase in ("hola", "buenas", "¿quién eres?", "gracias", "cuéntame un chiste"):
        assert main._is_small_talk(phrase)
        assert not main._requires_research(phrase)


def test_factual_and_current_queries_are_researched():
    assert main._requires_research("¿La ciencia oficial tiene evidencia de que X sea cierto?")
    assert main._requires_research("¿Qué ocurrió hoy en las elecciones?")
    assert not main._requires_research("Cuéntame algo interesante")


def test_hola_calls_llm_without_search(monkeypatch):
    async def fake_llm(provider, model, api_key, messages, max_tokens=1600):
        assert provider == "groq"
        assert messages[-1]["content"].startswith("CONSULTA ACTUAL (conversación directa")
        return "Hola. Soy H27, una IA escéptica y metódica."

    def forbidden_search(query):
        raise AssertionError("A greeting must not trigger web search")

    monkeypatch.setattr(main, "_call_llm", fake_llm)
    monkeypatch.setattr(main, "_research_sync", forbidden_search)

    client = TestClient(main.app)
    response = client.post("/chat", json={
        "message": "hola",
        "provider": "groq",
        "model": "llama-3.3-70b-versatile",
        "api_key": "test-key-not-real",
    })
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["research_status"] == "skipped"
    assert body["sources"] == []
    assert "H27" in body["answer"]


def test_missing_key_does_not_return_raw_search_results(monkeypatch):
    def forbidden_search(query):
        raise AssertionError("No search should happen without a configured LLM key")

    monkeypatch.setattr(main, "_research_sync", forbidden_search)
    client = TestClient(main.app)
    response = client.post("/chat", json={"message": "hola"})
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "llm_not_configured"
    assert body["research_status"] == "not_run"
    assert body["sources"] == []
    assert "configura una clave gratuita de Groq" in body["answer"]


def test_provider_connection_route_uses_selected_provider(monkeypatch):
    async def fake_llm(provider, model, api_key, messages, max_tokens=1600):
        assert provider == "openrouter"
        assert api_key == "unit-test-key"
        return "H27 conexión correcta."

    monkeypatch.setattr(main, "_call_llm", fake_llm)
    client = TestClient(main.app)
    response = client.post("/test-llm", json={
        "provider": "openrouter",
        "model": "meta-llama/llama-3.3-70b-instruct:free",
        "api_key": "unit-test-key",
    })
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
