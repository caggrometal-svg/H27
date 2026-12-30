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
