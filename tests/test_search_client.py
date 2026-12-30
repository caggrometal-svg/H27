import asyncio

from search_client import _DuckDuckGoParser, _items, _norm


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
