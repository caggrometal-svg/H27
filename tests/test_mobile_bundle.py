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
    assert 'const skipped=metadata.research_status==="skipped"' in app
    assert '"TOR · no consultado"' in app


def test_hybrid_llm_configuration_is_session_scoped_and_uses_server_proxy():
    html = Path("web/index.html").read_text()
    app = Path("web/app.js").read_text()
    backend = Path("main.py").read_text()

    assert 'id="settings-open"' in html
    assert 'id="groq-key"' in html
    assert 'id="llm-test"' in html
    assert 'id="llm-save"' in html
    assert 'sessionStorage.setItem(GROQ_KEY,value)' in app
    assert 'sessionStorage.removeItem(GROQ_KEY)' in app
    assert 'localStorage.setItem(GROQ_KEY' not in app
    assert 'apiUrl("/llm/chat")' in app
    assert 'if(key)headers["X-Groq-API-Key"]=key' in app
    assert 'role:"system",content:SYSTEM_PROMPT' in app
    assert 'priorHistory.slice(-6)' in app
    assert 'slice(0,10000)' in app
    assert 'healthRetryDelay' in app
    assert 'healthInFlight' in app
    assert 'rateLimitDegraded' in app
    assert 'rate_limit_store_degraded' in app
    assert 'H27_GROQ_API_KEY' in backend
    assert 'server_llm_ready' in backend
    assert 'api.groq.com' not in app
    assert 'openai/gpt-oss-120b' in backend
    assert 'reasoning_effort' in backend
    assert 'include_reasoning' in backend
    assert 'X-Groq-API-Key' in backend


def test_android_onion_links_are_routed_to_tor_browser_bridge():
    app = Path("web/app.js").read_text()
    workflow = Path(".github/workflows/build-apk.yml").read_text()

    assert 'window.H27Native.openTor(u.href)' in app
    assert 'u.hostname.toLowerCase().endsWith(".onion")' in app
    assert 'tor_indexed_url_count' in app
    assert 'tor_rejected_url_count' in app
    assert 'tor_query_error_count' in app
    assert 'fallos parciales' in app
    assert 'page_status==="tor_read"?"leída por Tor"' in app
    assert 'solo extracto' in app
    assert 'org.torproject.torbrowser' in workflow
    assert 'addJavascriptInterface' in workflow
    assert 'Abrir servicio .onion con Tor Browser' in app


def test_android_first_run_identity_and_keyboard_safe_composer():
    html = Path("web/index.html").read_text()
    app = Path("web/app.js").read_text()
    style = Path("web/style.css").read_text()

    assert "<title>H27</title>" in html
    assert "Ponle un nombre a tu IA" in html
    assert 'if(!localStorage.getItem(AI_NAME_KEY))openNameDialog();' in app
    assert "visualViewport.addEventListener" in app
    assert "var(--h27-viewport-height" in style
    assert "position: fixed" in style
    assert "overflow-y: auto !important" in style
    assert ".composer" in style and "flex: 0 0 auto" in style
