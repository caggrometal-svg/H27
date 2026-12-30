import asyncio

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


def test_search_keeps_all_results_when_query_has_only_stopwords():
    rows = [{"title": "Example", "url": "https://example.org", "snippet": "Example page"}]
    assert _filter_relevant(rows, "busca fuentes") == rows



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
