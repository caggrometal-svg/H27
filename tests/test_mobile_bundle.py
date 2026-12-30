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
