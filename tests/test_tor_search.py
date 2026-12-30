import pytest

from tor_search import (
    DEFAULT_AHMIA_ONION,
    _AhmiaParser,
    _normalise_onion_results,
    _onion_base_url,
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


def test_disabled_tor_does_not_open_a_proxy(monkeypatch):
    monkeypatch.setenv("H27_TOR_ENABLED", "false")
    import asyncio
    result = asyncio.run(buscar_tor("test"))
    assert result["status"] == "disabled"
    assert result["results"] == []
