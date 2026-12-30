from pathlib import Path


def test_android_uses_bundled_interface_and_remote_api():
    config = Path("capacitor.config.ts").read_text()
    app = Path("web/app.js").read_text()
    workflow = Path(".github/workflows/build-apk.yml").read_text()

    assert 'webDir: "web"' in config
    assert "server:" not in config
    assert "server.url" not in config
    assert 'https://h27.onrender.com' in app
    assert 'apiUrl("/chat")' in app
    assert 'apiUrl("/health")' in app
    assert "AbortSignal.timeout(90000)" in app
    assert "setInterval" in app
    assert "assembleDebug" in workflow
    assert "identity-20261230" not in workflow


def test_conversational_answers_are_not_labeled_as_web_search():
    app = Path("web/app.js").read_text()
    assert 'metadata.research_status==="skipped"' in app
    assert '"Conversación local · sin búsqueda web"' in app
    assert '"TOR · no consultado"' in app
