import asyncio

import pytest

from search_client import _DuckDuckGoParser, _filter_relevant, _items, _norm


def test_mcp_structured_content_results_are_extracted():
    payload = {
        "structuredContent": {
            "results": [{"title": "Example", "url": "https://example.org/a"}]
        }
    }
    assert _items(payload)[0]["title"] == "Example"


def test_mcp_text_content_results_are_extracted():
    payload = {
        "content": [{
            "type": "text",
            "text": '{"results":[{"title":"Example","url":"https://example.org"}]}',
        }]
    }
    assert _items(payload)[0]["url"] == "https://example.org"


def test_search_results_reject_invalid_schemes_and_deduplicate():
    rows = _norm([
        {"title": "bad", "url": "javascript:alert(1)"},
        {"title": "one", "url": "https://example.org/a"},
        {"title": "duplicate", "url": "https://example.org/a/"},
    ])
    assert len(rows) == 1
    assert rows[0]["title"] == "one"


def test_duckduckgo_html_parser_extracts_result_links():
    parser = _DuckDuckGoParser()
    parser.feed("""
      <a class="result__a" href="https://example.org/page">Example <b>page</b></a>
      <td class="result__snippet">A useful result snippet.</td>
    """)
    assert parser.results[0]["url"] == "https://example.org/page"
    assert "Example page" == parser.results[0]["title"]
    assert "useful result" in parser.results[0]["snippet"]



def test_search_filters_results_unrelated_to_the_original_query():
    rows = [
        {"title": "Busca - significado en español", "url": "https://dle.rae.es/buscar", "snippet": "Definición del verbo buscar."},
        {"title": "Ahmia — Search Tor Hidden Services", "url": "https://ahmia.fi/", "snippet": "Search hidden services on the Tor network."},
    ]
    filtered = _filter_relevant(rows, "busca fuentes verificables sobre Ahmia buscador servicios onion")
    assert [row["url"] for row in filtered] == ["https://ahmia.fi/"]


def test_search_rejects_all_results_when_query_has_only_stopwords():
    rows = [{"title": "Example", "url": "https://example.org", "snippet": "Example page"}]
    assert _filter_relevant(rows, "busca fuentes") == []



def test_irrelevant_clawifi_results_fall_through_to_relevant_webrouter(monkeypatch):
    import asyncio
    import search_client

    async def clawifi(_query):
        return _norm([{
            "title": "Busca - significado en español",
            "url": "https://dle.rae.es/buscar",
            "snippet": "Definición del verbo buscar.",
        }])

    async def webrouter(_query):
        return _norm([{
            "title": "Ahmia — Search Tor Hidden Services",
            "url": "https://ahmia.fi/",
            "snippet": "Ahmia searches hidden services on the Tor network.",
        }])

    async def public(_query):
        return [], "none"

    monkeypatch.setattr(search_client, "_clawifi", clawifi)
    monkeypatch.setattr(search_client, "_webrouter", webrouter)
    monkeypatch.setattr(search_client, "_public_fallback", public)

    rows, provider, _errors = asyncio.run(
        search_client._buscar_una(
            "busca fuentes verificables sobre Ahmia buscador servicios onion",
            "busca fuentes verificables sobre Ahmia buscador servicios onion",
        )
    )
    assert provider == "WebRouter"
    assert rows[0]["url"] == "https://ahmia.fi/"


def test_relevance_filter_does_not_accept_unrelated_onion_url():
    from search_client import _filter_relevant
    rows = [
        {"title": "Redirection help for adults", "url": "http://example.onion/",
         "snippet": "Support and referral information for adults."},
        {"title": "Ahmia — Search Tor Hidden Services", "url": "https://ahmia.fi/",
         "snippet": "Search hidden services on the Tor network."},
    ]
    filtered = _filter_relevant(rows, "ahmia buscador servicios onion")
    assert [row["url"] for row in filtered] == ["https://ahmia.fi/"]


def test_short_spanish_query_matches_english_search_results():
    rows = [{
        "title": "Flat Earth: why the planet is not flat",
        "url": "https://example.org/flat-earth",
        "snippet": "Evidence about the shape of Earth.",
    }]
    filtered = _filter_relevant(rows, "la tierra es plana")
    assert filtered == rows


def test_expanded_query_retries_exact_user_wording(monkeypatch):
    import asyncio
    import search_client

    base_query = "la tierra es plana"
    expected = _norm([{
        "title": "Flat Earth: evidence about our planet",
        "url": "https://example.org/earth",
        "snippet": "Scientific evidence about Earth shape shows Earth is not flat.",
    }])

    async def clawifi(_query):
        return []

    async def webrouter(query):
        return expected if query == base_query else []

    async def public(_query):
        return [], "none"

    monkeypatch.setattr(search_client, "_clawifi", clawifi)
    monkeypatch.setattr(search_client, "_webrouter", webrouter)
    monkeypatch.setattr(search_client, "_public_fallback", public)

    rows, provider, _errors = asyncio.run(
        search_client._buscar_una(
            base_query + " sitio oficial documentación fuente primaria",
            base_query,
        )
    )
    assert rows == expected
    assert provider == "WebRouter"


def test_adn_search_accepts_english_dna_results():
    rows = [{
        "title": "What is DNA? Deoxyribonucleic acid",
        "url": "https://example.org/dna",
        "snippet": "DNA stores genetic information.",
    }]
    assert _filter_relevant(rows, "Qe es el adn?") == rows


def test_adn_search_rejects_unrelated_hola_vpn_result():
    rows = [{
        "title": "Hola VPN - Your Website Unblocker",
        "url": "https://hola.org/",
        "snippet": "Unblock websites with Hola VPN.",
    }]
    assert _filter_relevant(rows, "Qe es el adn?") == []


def test_duckduckgo_uses_one_short_attempt_and_fails_fast(monkeypatch):
    import httpx
    import search_client

    class FakeClient:
        def __init__(self):
            self.calls = 0
            self.kwargs = None

        async def get(self, url, **kwargs):
            self.calls += 1
            self.kwargs = kwargs
            request = httpx.Request("GET", url)
            raise httpx.ConnectTimeout("blocked standard host", request=request)

    client = FakeClient()
    rows = asyncio.run(search_client._duckduckgo("python 3.12 release notes", client))
    assert rows == []
    assert client.calls == 1
    assert client.kwargs["timeout"].connect == 1.2
    assert client.kwargs["timeout"].read == 3.5


def test_clawifi_headers_use_bearer_without_exposing_secret():
    import search_client

    headers = search_client._clawifi_headers("test-secret-not-for-logs")
    assert headers["Authorization"] == "Bearer test-secret-not-for-logs"
    assert headers["Accept"] == "application/json, text/event-stream"
    assert "test-secret-not-for-logs" not in str({
        "authorization_header_sent": bool(headers.get("Authorization"))
    })


def test_clawifi_http_error_log_includes_stage_and_status(capsys):
    import httpx
    import search_client
    import time

    response = httpx.Response(
        429,
        request=httpx.Request("POST", "https://api.clawifi.dev/mcp"),
    )
    with pytest.raises(httpx.HTTPStatusError):
        search_client._clawifi_raise_for_status(response, "tools_call", time.monotonic(), auth_header_sent=True)

    logged = capsys.readouterr().out
    assert '"provider": "Clawifi"' in logged
    assert '"stage": "tools_call"' in logged
    assert '"http_status": 429' in logged
    assert '"authorization_header_sent": true' in logged


def test_adn_relevance_requires_molecular_context():
    unrelated = [{
        "title": "ADN Advanced Digital Network Distribution",
        "url": "https://example.org/company",
        "snippet": "IT services and consulting company.",
    }]
    relevant = [{
        "title": "Ácido desoxirribonucleico (ADN)",
        "url": "https://www.genome.gov/es/genetics-glossary/acido-desoxirribonucleico-adn",
        "snippet": "El ADN almacena información genética.",
    }]
    assert _filter_relevant(unrelated, "Qué es el ADN?") == []
    assert _filter_relevant(relevant, "Qué es el ADN?") == relevant


def test_duckduckgo_does_not_retry_after_standard_host_timeout(monkeypatch):
    import httpx
    import search_client

    class FakeClient:
        def __init__(self):
            self.urls = []

        async def get(self, url, **kwargs):
            self.urls.append(url)
            request = httpx.Request("GET", url)
            raise httpx.ConnectTimeout("blocked standard host", request=request)

    async def fake_sleep(_delay):
        raise AssertionError("DuckDuckGo must not back off or retry")

    monkeypatch.setattr(search_client.asyncio, "sleep", fake_sleep)
    client = FakeClient()
    rows = asyncio.run(search_client._duckduckgo("python 3.12 release notes", client))
    assert rows == []
    assert client.urls == ["https://html.duckduckgo.com/html/"]
def test_chat_uses_clawifi_once_for_multiple_search_variants(monkeypatch):
    import search_client

    calls = []

    async def clawifi(query):
        calls.append(query)
        return []

    webrouter_calls = []

    async def webrouter(query):
        webrouter_calls.append(query)
        return _norm([{
            "title": "Earth is not flat",
            "url": "https://example.org/earth",
            "snippet": "Evidence about the shape of planet Earth.",
        }])

    async def public(_query):
        return [], "none"

    monkeypatch.setattr(search_client, "_clawifi", clawifi)
    monkeypatch.setattr(search_client, "_webrouter", webrouter)
    monkeypatch.setattr(search_client, "_public_fallback", public)

    result = asyncio.run(search_client.buscar("la tierra es plana"))
    assert len(calls) == 1
    assert len(webrouter_calls) == 1
    assert result["status"] == "ok"
    assert "WebRouter" in result["provider"]


def test_earth_shape_relevance_rejects_flat_earth_society_membership_page():
    society = [{
        "title": "The Flat Earth Society",
        "url": "https://theflatearthsociety.org/home/index.php",
        "snippet": "The Flat Earth Society is launching its new website and opening membership.",
    }]
    scientific = [{
        "title": "Earth shape and geodesy",
        "url": "https://science.nasa.gov/earth/",
        "snippet": "Earth is an oblate spheroid; geodesy describes its shape and geoid.",
    }]
    assert _filter_relevant(society, "la tierra es plana") == []
    assert _filter_relevant(scientific, "la tierra es plana") == scientific


def test_chat_filters_onion_results_with_actual_ahmia_query_variant(monkeypatch):
    import search_client

    async def no_conventional(_query, _relevance_query=None, **kwargs):
        return [], "none", []

    async def fake_tor(_query):
        return {
            "status": "ok",
            "provider": "Ahmia/Tor",
            "results": [{
                "title": "Cybersecurity service",
                "url": "http://security123.onion/",
                "snippet": "Computer security resources and defensive tools.",
            }],
            "query_used": "security",
            "socks_status": "active",
            "http_status": 200,
            "query_attempts": 1,
        }

    monkeypatch.setattr(search_client, "tor_enabled", lambda: True)
    monkeypatch.setattr(search_client, "buscar_tor", fake_tor)
    monkeypatch.setattr(search_client, "_buscar_una", no_conventional)

    result = asyncio.run(
        search_client.buscar("servicios ocultos relacionados con seguridad informática")
    )
    assert result["status"] == "ok"
    assert result["socks_status"] == "active"
    assert result["tor_http_status"] == 200
    assert result["query_attempts"] == 1
    assert result["onion_url_count"] == 1
    assert result["tor_status"] == "ok"
    assert any(row["url"].endswith(".onion/") for row in result["results"])


def test_chat_discards_unrelated_ahmia_onion_results(monkeypatch):
    import search_client

    async def no_conventional(_query, _relevance_query=None, **kwargs):
        return [], "none", []

    async def fake_tor(_query):
        return {
            "status": "ok",
            "provider": "Ahmia/Tor",
            "results": [
                {
                    "title": "Hire hackers for social media accounts",
                    "url": "http://unrelated123.onion/",
                    "snippet": "Account access and social media services.",
                },
                {
                    "title": "Security research and cybersecurity",
                    "url": "http://securityresearch123.onion/",
                    "snippet": "Information security research and defensive tools.",
                },
            ],
            "query_used": "security",
        }

    monkeypatch.setattr(search_client, "tor_enabled", lambda: True)
    monkeypatch.setattr(search_client, "buscar_tor", fake_tor)
    monkeypatch.setattr(search_client, "_buscar_una", no_conventional)

    result = asyncio.run(
        search_client.buscar("servicios ocultos relacionados con seguridad informática")
    )
    onion_urls = [
        row["url"] for row in result["results"]
        if ".onion" in row["url"]
    ]
    assert onion_urls == ["http://securityresearch123.onion/"]


def test_clawifi_401_falls_back_without_retrying_auth_failure(monkeypatch):
    import asyncio
    import httpx
    import search_client

    calls = {"clawifi": 0, "fallback": 0}

    async def clawifi(_query):
        calls["clawifi"] += 1
        request = httpx.Request("POST", "https://api.clawifi.dev/mcp")
        response = httpx.Response(401, request=request)
        raise httpx.HTTPStatusError("unauthorized", request=request, response=response)

    async def webrouter(_query):
        return [{"title": "Fallback result", "url": "https://fallback.example/result",
                 "snippet": "Relevant result"}]

    async def public(_query):
        calls["fallback"] += 1
        return [], "none"

    monkeypatch.setattr(search_client, "_clawifi", clawifi)
    monkeypatch.setattr(search_client, "_webrouter", webrouter)
    monkeypatch.setattr(search_client, "_public_fallback", public)

    rows, provider, errors = asyncio.run(search_client._buscar_una("relevant query"))
    assert rows and rows[0]["url"] == "https://fallback.example/result"
    assert provider == "WebRouter"
    assert calls["clawifi"] == 1
    assert calls["fallback"] == 1
    assert errors == ["Clawifi: HTTPStatusError"]



def test_clawifi_missing_key_fails_before_network(monkeypatch):
    import search_client
    monkeypatch.delenv("CLAWIFI_API_KEY", raising=False)

    class NeverClient:
        def __init__(self, **kwargs):
            raise AssertionError("network client must not be created without a key")

    monkeypatch.setattr(search_client.httpx, "AsyncClient", NeverClient)
    with pytest.raises(RuntimeError, match="CLAWIFI_API_KEY no definida"):
        asyncio.run(search_client._clawifi("test query"))


def test_real_clawifi_401_sends_auth_header_and_falls_back(monkeypatch, capsys):
    import httpx
    import search_client

    monkeypatch.setenv("CLAWIFI_API_KEY", "test-key-not-a-real-secret")
    sent_headers = []

    class FakeClient:
        def __init__(self, **kwargs):
            pass
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            return False
        async def post(self, url, headers=None, json=None):
            sent_headers.append(dict(headers or {}))
            request = httpx.Request("POST", url)
            if len(sent_headers) == 1:
                return httpx.Response(200, json={"result": {}},
                                      headers={"mcp-session-id": "test-session"},
                                      request=request)
            if len(sent_headers) == 2:
                return httpx.Response(202, request=request)
            return httpx.Response(401, request=request)

    monkeypatch.setattr(search_client.httpx, "AsyncClient", FakeClient)

    async def webrouter(_query):
        return [{"title": "Fallback result", "url": "https://fallback.example/result",
                 "snippet": "Relevant result"}]

    async def public(_query):
        return [], "none"

    monkeypatch.setattr(search_client, "_webrouter", webrouter)
    monkeypatch.setattr(search_client, "_public_fallback", public)
    rows, provider, errors = asyncio.run(search_client._buscar_una("relevant query"))

    assert rows and provider == "WebRouter"
    assert errors == ["Clawifi: HTTPStatusError"]
    assert len(sent_headers) == 3
    assert all(h.get("Authorization") == "Bearer test-key-not-a-real-secret" for h in sent_headers)
    assert sent_headers[2].get("MCP-Protocol-Version") == "2024-11-05"
    logged = capsys.readouterr().out
    assert '"authorization_header_sent": true' in logged
    assert "test-key-not-a-real-secret" not in logged


def test_tor_filter_rejects_generic_security_mentions_and_keeps_specific_infosec(capsys):
    import search_client
    rows = [
        {"title": "Cybersecurity research portal", "url": "http://cyber123.onion/",
         "snippet": "Defensive computer security tools"},
        {"title": "Security research portal", "url": "http://generic123.onion/",
         "snippet": "General research"},
        {"title": "Informatica blog", "url": "http://blog123.onion/",
         "snippet": "Personal writing"},
        {"title": "Escrow marketplace", "url": "http://market123.onion/",
         "snippet": "Security for marketplace transactions"},
    ]
    accepted = search_client._filter_tor_relevant(
        rows, "servicios ocultos relacionados con seguridad informática"
    )
    assert [row["url"] for row in accepted] == ["http://cyber123.onion/"]
    log = capsys.readouterr().out
    assert '"discarded": 3' in log
    assert "missing_infosec_context" in log


def test_tor_filter_accepts_technical_infosec_synonyms_without_exact_security_word():
    import search_client
    rows = [
        {"title": "Penetration testing research", "url": "http://pentest123.onion/",
         "snippet": "Defensive network assessment tools and vulnerability auditing."},
        {"title": "Vulnerability research library", "url": "http://vuln123.onion/",
         "snippet": "Security advisories, patch analysis and responsible disclosure."},
        {"title": "Cybersecurity directory", "url": "http://directory123.onion/",
         "snippet": "General links and listings."},
    ]
    accepted = search_client._filter_tor_relevant(
        rows, "servicios ocultos relacionados con seguridad informática"
    )
    assert [row["url"] for row in accepted] == [
        "http://pentest123.onion/", "http://vuln123.onion/"
    ]


def test_tor_filter_does_not_accept_bare_cybersecurity_label():
    import search_client
    rows = [{
        "title": "Cybersecurity",
        "url": "http://bare123.onion/",
        "snippet": "A directory.",
    }]
    assert search_client._filter_tor_relevant(
        rows, "servicios ocultos relacionados con seguridad informática"
    ) == []


def test_search_aggregates_clawifi_webrouter_and_public_indexes(monkeypatch):
    import search_client

    async def clawifi(_query):
        return [{"title": "Alpha evidence", "url": "https://alpha.example/report",
                 "snippet": "Relevant topic research."}]

    async def webrouter(_query):
        return [{"title": "Beta evidence", "url": "https://beta.example/report",
                 "snippet": "Relevant topic analysis."}]

    async def public(_query):
        return ([{"title": "Gamma evidence", "url": "https://gamma.example/report",
                  "snippet": "Relevant topic study."}], "DuckDuckGo+Bing RSS")

    monkeypatch.setattr(search_client, "_clawifi", clawifi)
    monkeypatch.setattr(search_client, "_webrouter", webrouter)
    monkeypatch.setattr(search_client, "_public_fallback", public)

    rows, provider, errors = asyncio.run(search_client._buscar_una("relevant topic"))
    assert len(rows) == 3
    assert provider == "Clawifi+WebRouter+DuckDuckGo+Bing RSS"
    assert errors == []


def test_q9_reports_filtered_instead_of_empty_when_ahmia_had_unrelated_hits(monkeypatch):
    import asyncio
    import search_client
    monkeypatch.setenv("H27_TOR_ENABLED", "true")

    async def no_public(*args, **kwargs):
        return [], "none", []

    async def ahmia(_query):
        return {
            "status": "ok",
            "results": [{
                "title": "Security research portal",
                "url": "http://genericdirectory123.onion/",
                "snippet": "General research and unrelated listings.",
            }],
            "http_status": 200,
            "socks_status": "active",
            "query_attempts": 4,
            "query_error_count": 0,
        }

    monkeypatch.setattr(search_client, "_buscar_una", no_public)
    monkeypatch.setattr(search_client, "buscar_tor", ahmia)
    result = asyncio.run(search_client.buscar("seguridad informática"))
    assert result["tor_status"] == "filtered"
    assert result["tor_indexed_url_count"] == 1
    assert result["tor_rejected_url_count"] == 1
    assert result["onion_url_count"] == 0
