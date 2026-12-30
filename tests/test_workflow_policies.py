from pathlib import Path

from fastapi.testclient import TestClient

import main


def test_health_reports_server_model_readiness_without_exposing_secret(monkeypatch):
    secret = "gsk_" + "x" * 32
    monkeypatch.setenv("H27_GROQ_API_KEY", secret)
    response = TestClient(main.app).get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["server_llm_ready"] is True
    assert data["client_llm_api_key_required"] is False
    assert data["llm_key_source"] == "render_env"
    assert secret not in response.text


def test_apk_workflow_has_no_manual_or_pre_ci_bypass():
    workflow = Path(".github/workflows/build-apk.yml").read_text(encoding="utf-8")
    assert "workflow_run:" in workflow
    assert "branches: [main]" in workflow
    assert "workflow_dispatch:" not in workflow
    assert "needs: [verify-ci]" in workflow
    assert "github.event.workflow_run.conclusion == 'success'" in workflow
    assert "github.event.workflow_run.head_branch == 'main'" in workflow


def test_llm_proxy_uses_server_key_without_client_header(monkeypatch):
    import asyncio

    secret = "gsk_" + "s" * 32
    captured = {}
    monkeypatch.setenv("H27_GROQ_API_KEY", secret)

    class FakeResponse:
        status_code = 200
        headers = {}
        def json(self):
            return {"choices": [{"message": {"content": "H27 conectado."}}]}

    class FakeClient:
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            return False
        async def post(self, url, headers=None, json=None):
            captured.update(headers or {})
            return FakeResponse()

    monkeypatch.setattr(main.httpx, "AsyncClient", lambda **kwargs: FakeClient())
    payload = main.LLMRequest(messages=[
        main.LLMMessage(role="system", content="You are H27."),
        main.LLMMessage(role="user", content="Test."),
    ])
    result = asyncio.run(main.llm_chat(payload, ""))
    assert result["answer"] == "H27 conectado."
    assert captured["Authorization"] == "Bearer " + secret
