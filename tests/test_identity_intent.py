import pytest
from fastapi.testclient import TestClient

import main


def test_short_identity_question_is_meta_without_search(monkeypatch):
    async def unexpected_search(_query):
        pytest.fail("identity questions must not invoke web search")

    monkeypatch.setattr(main, "buscar", unexpected_search)
    client = TestClient(main.app)

    response = client.post("/chat", json={"message": "Tu nombre ?"})
    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "META"
    assert body["answer"] == "Soy H27, Honestidad27. ¿Qué quieres consultar?"
    assert body["sources"] == []
    assert body["query"] == ""
    assert body["research_status"] == "skipped"
