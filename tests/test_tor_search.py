import pytest

from tor_search import (
    DEFAULT_AHMIA_ONION,
    _AhmiaParser,
    _normalise_onion_results,
    _onion_base_url,
    DEFAULT_TOR_SOCKS_URL,
    _onion_target,
    buscar_tor,
    tor_enabled,
)


def test_tor_is_disabled_by_default(monkeypatch):
    monkeypatch.delenv("H27_TOR_ENABLED", raising=False)
    assert tor_enabled() is False


def test_tor_accepts_explicit_enable(monkeypatch):
    monkeypatch.setenv("H27_TOR_ENABLED", "true")
    assert tor_enabled() is True


def test_ahmia_default_is_a_valid_onion_url(monkeypatch):
    monkeypatch.delenv("H27_AHMIA_ONION_URL", raising=False)
    assert _onion_base_url() == DEFAULT_AHMIA_ONION


def test_rejects_non_onion_index_override(monkeypatch):
    monkeypatch.setenv("H27_AHMIA_ONION_URL", "https://example.com")
    with pytest.raises(ValueError):
        _onion_base_url()


def test_only_http_onion_targets_are_returned():
    assert _onion_target("http://validaddress.onion/path")
    assert _onion_target("https://example.com") == ""
    assert _onion_target("javascript:alert(1)") == ""


def test_ahmia_redirect_url_is_unwrapped():
    wrapped = "https://ahmia.fi/redirect/?redirect_url=http%3A%2F%2Fabc123.onion%2F"
    assert _onion_target(wrapped) == "http://abc123.onion/"


def test_ahmia_parser_extracts_token_and_result_rows():
    parser = _AhmiaParser()
    parser.feed("""
      <form id="searchForm">
        <input type="hidden" name="csrf" value="token123">
      </form>
      <ul>
        <li class="result">
          <h4><a href="http://abc123.onion/page">Example hidden service</a></h4>
          <p>Publicly indexed description.</p>
        </li>
      </ul>
    """)
    rows = _normalise_onion_results(parser.rows)
    assert parser.token_name == "csrf"
    assert parser.token_value == "token123"
    assert len(rows) == 1
    assert rows[0]["url"] == "http://abc123.onion/page"
    assert rows[0]["title"] == "Example hidden service"
    assert "indexed" in rows[0]["snippet"]
    assert parser.result_markup_detected is True


def test_ahmia_empty_results_requires_explicit_result_markup():
    parser = _AhmiaParser()
    parser.feed('<p id="noResults">Sorry, but Ahmia couldn\'t find results for this query.</p>')
    assert parser.result_markup_detected is True
    assert parser.explicit_no_results is True


def test_ahmia_javascript_shell_is_not_reported_as_no_matches():
    parser = _AhmiaParser()
    parser.feed("<html><body>Unfortunately we have not deployed non-JavaScript version of Ahmia yet.</body></html>")
    assert parser.result_markup_detected is False
    assert parser.explicit_no_results is False
    assert _normalise_onion_results(parser.rows) == []


def test_tor_uses_non_conflicting_local_socks_port(monkeypatch):
    monkeypatch.delenv("H27_TOR_SOCKS_URL", raising=False)
    assert DEFAULT_TOR_SOCKS_URL == "socks5h://127.0.0.1:19050"


def test_rejects_remote_or_invalid_socks_proxy(monkeypatch):
    import asyncio
    monkeypatch.setenv("H27_TOR_ENABLED", "true")
    monkeypatch.setenv("H27_TOR_SOCKS_URL", "http://127.0.0.1:19050")
    result = asyncio.run(buscar_tor("test"))
    assert result["status"] == "unavailable"
    assert result["error"] == "invalid_local_socks_proxy"


def test_disabled_tor_does_not_open_a_proxy(monkeypatch):
    monkeypatch.setenv("H27_TOR_ENABLED", "false")
    import asyncio
    result = asyncio.run(buscar_tor("test"))
    assert result["status"] == "disabled"
    assert result["results"] == []

def test_dual_search_keeps_normal_results_when_tor_fails(monkeypatch):
    import asyncio
    import search_client

    async def normal(_query, _relevance_query=None, **kwargs):
        return ([{"title": "Normal", "url": "https://example.org", "snippet": "web"}],
                "DuckDuckGo", [])

    async def tor(_query):
        return {"status": "unavailable", "provider": "Ahmia/Tor", "results": []}

    monkeypatch.setattr(search_client, "_buscar_una", normal)
    monkeypatch.setattr(search_client, "buscar_tor", tor)
    monkeypatch.setattr(search_client, "tor_enabled", lambda: True)

    result = asyncio.run(search_client.buscar("test onion"))
    assert result["status"] == "ok"
    assert result["results"][0]["url"] == "https://example.org"
    assert result["tor_status"] == "unavailable"


def test_dual_search_merges_onion_results_without_replacing_web(monkeypatch):
    import asyncio
    import search_client

    async def normal(_query, _relevance_query=None, **kwargs):
        return ([{"title": "Normal", "url": "https://example.org", "snippet": "web"}],
                "DuckDuckGo", [])

    async def tor(_query):
        return {
            "status": "ok", "provider": "Ahmia/Tor",
            "results": [{"title": "Test Onion Services", "url": "http://abc123.onion/", "snippet": "A test onion service index."}],
        }

    monkeypatch.setattr(search_client, "_buscar_una", normal)
    monkeypatch.setattr(search_client, "buscar_tor", tor)
    monkeypatch.setattr(search_client, "tor_enabled", lambda: True)

    result = asyncio.run(search_client.buscar("test onion"))
    urls = {item["url"] for item in result["results"]}
    assert "https://example.org" in urls
    assert "http://abc123.onion/" in urls
    assert "Ahmia/Tor" in result["provider"]

def test_tor_timeout_does_not_break_conventional_results(monkeypatch):
    import asyncio
    import search_client

    async def normal(_query, _relevance_query=None, **kwargs):
        return ([{"title": "Normal", "url": "https://example.org", "snippet": "web"}],
                "DuckDuckGo", [])

    async def slow_tor(_query):
        await asyncio.sleep(1)
        return {"status": "ok", "provider": "Ahmia/Tor", "results": []}

    monkeypatch.setattr(search_client, "_buscar_una", normal)
    monkeypatch.setattr(search_client, "buscar_tor", slow_tor)
    monkeypatch.setattr(search_client, "tor_enabled", lambda: True)
    monkeypatch.setattr(search_client, "TOR_SEARCH_BUDGET_SECONDS", 0.01)

    result = asyncio.run(search_client.buscar("test onion"))
    assert result["status"] == "ok"
    assert result["results"][0]["url"] == "https://example.org"
    assert result["tor_status"] == "unavailable"


def test_ahmia_search_reports_http_token_markup_and_onion_count(monkeypatch, capsys):
    import asyncio
    import tor_search

    monkeypatch.setenv("H27_TOR_ENABLED", "true")

    class FakeResponse:
        status_code = 200

        def __init__(self, text):
            self.text = text

        def raise_for_status(self):
            return None

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, params=None):
            if not url.endswith("/search/"):
                return FakeResponse(
                    '<form id="searchForm"><input type="hidden" name="csrf" value="abc"></form>'
                )
            return FakeResponse(
                '<ul><li class="result"><h4><a href="http://abc123.onion/">'
                'Security test service</a></h4><p>Security information.</p></li></ul>'
            )

    async def socks_active(_proxy):
        return "active"

    monkeypatch.setattr(tor_search, "_probe_socks", socks_active)
    monkeypatch.setattr(tor_search.httpx, "AsyncClient", lambda **kwargs: FakeClient())
    result = asyncio.run(tor_search.buscar_tor("servicios de seguridad"))
    assert result["status"] == "ok"
    assert result["http_status"] == 200
    assert result["form_token_detected"] is True
    assert result["result_markup_detected"] is True
    assert result["onion_url_count"] == 1
    assert result["results"][0]["url"] == "http://abc123.onion/"

    logged = capsys.readouterr().out
    assert '"event": "ahmia_search"' in logged
    assert '"http_status": 200' in logged
    assert '"onion_url_count": 1' in logged


def test_ahmia_retries_english_security_terms_when_spanish_query_is_empty(monkeypatch, capsys):
    import asyncio
    import tor_search

    monkeypatch.setenv("H27_TOR_ENABLED", "true")

    class FakeResponse:
        status_code = 200

        def __init__(self, text):
            self.text = text

        def raise_for_status(self):
            return None

    class FakeClient:
        def __init__(self):
            self.queries = []

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, params=None):
            if not url.endswith("/search/"):
                return FakeResponse(
                    '<form id="searchForm"><input type="hidden" name="csrf" value="abc"></form>'
                )
            query = params["q"]
            self.queries.append(query)
            if query == "Busca servicios ocultos relacionados con seguridad informática":
                return FakeResponse(
                    '<div id="results"><p>No results found</p></div>'
                )
            return FakeResponse(
                '<ul><li class="result"><a href="http://security123.onion/">'
                'Security service</a><p>Cybersecurity service.</p></li></ul>'
            )

    fake = FakeClient()

    async def socks_active(_proxy):
        return "active"

    monkeypatch.setattr(tor_search, "_probe_socks", socks_active)
    monkeypatch.setattr(tor_search.httpx, "AsyncClient", lambda **kwargs: fake)
    result = asyncio.run(
        tor_search.buscar_tor("Busca servicios ocultos relacionados con seguridad informática")
    )
    assert result["status"] == "ok"
    assert result["query_attempts"] >= 2
    assert result["onion_url_count"] == 1
    assert fake.queries[1] == "security"
    logged = capsys.readouterr().out
    assert '"query_attempts": 2' in logged



def test_probe_socks_requires_valid_socks5_handshake(monkeypatch):
    import asyncio
    import tor_search

    class FakeWriter:
        def __init__(self):
            self.sent = b""
            self.closed = False
        def write(self, value):
            self.sent += value
        async def drain(self):
            return None
        def close(self):
            self.closed = True
        async def wait_closed(self):
            return None

    writer = FakeWriter()

    class FakeReader:
        async def readexactly(self, count):
            assert count == 2
            return b"\x05\x00"

    async def fake_open_connection(host, port):
        assert host == "127.0.0.1" and port == 19050
        return FakeReader(), writer

    monkeypatch.setattr(tor_search.asyncio, "open_connection", fake_open_connection)
    result = asyncio.run(tor_search._probe_socks("socks5h://127.0.0.1:19050"))
    assert result == "active"
    assert writer.sent == b"\x05\x01\x00"
    assert writer.closed


def test_ahmia_keeps_successful_variants_when_another_query_times_out(monkeypatch):
    import asyncio
    import httpx
    import tor_search

    monkeypatch.setenv("H27_TOR_ENABLED", "true")

    class FakeResponse:
        status_code = 200
        text = '<ul><li class="result"><a href="http://abc123.onion/">Security research</a><p>Cybersecurity tools.</p></li></ul>'
        def raise_for_status(self):
            return None

    class FakeClient:
        def __init__(self):
            self.queries = []
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            return False
        async def get(self, url, params=None):
            if not url.endswith("/search/"):
                return type("Landing", (), {
                    "status_code": 200,
                    "text": '<form id="searchForm"><input type="hidden" name="csrf" value="abc"></form>',
                    "raise_for_status": lambda self: None,
                })()
            query = params["q"]
            self.queries.append(query)
            if query == "security":
                request = httpx.Request("GET", url)
                raise httpx.ReadTimeout("one variant timed out", request=request)
            return FakeResponse()

    fake = FakeClient()

    async def socks_active(_proxy):
        return "active"

    monkeypatch.setattr(tor_search, "_probe_socks", socks_active)
    monkeypatch.setattr(tor_search.httpx, "AsyncClient", lambda **kwargs: fake)
    result = asyncio.run(tor_search.buscar_tor("servicios de seguridad informática"))
    assert result["status"] == "ok"
    assert result["query_error_count"] == 1
    assert result["query_attempts"] == 4
    assert result["onion_url_count"] == 1
