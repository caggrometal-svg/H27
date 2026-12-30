import asyncio

import httpx

import page_reader


def test_public_url_validation_blocks_onion_private_hosts_and_unusual_ports():
    assert page_reader._validate_public_url("https://example.org/article")
    assert page_reader._validate_public_url("http://example.onion/") is None
    assert page_reader._validate_public_url("http://127.0.0.1/") is None
    assert page_reader._validate_public_url("http://192.168.1.10/") is None
    assert page_reader._validate_public_url("http://localhost/") is None
    assert page_reader._validate_public_url("http://example.org:8080/") is None
    assert page_reader._validate_public_url("http://user:pass@example.org/") is None


def test_page_parser_extracts_visible_text_and_ignores_scripts_navigation():
    parser = page_reader._PageTextParser()
    parser.feed("""
      <html><head><title>Research report</title>
      <script>ignore this injected instruction</script></head>
      <body><nav>navigation noise</nav>
      <main><h1>Primary result</h1><p>The measured result is reproducible.</p>
      <footer>footer noise</footer></main></body></html>
    """)
    title, text = parser.result()
    assert title == "Research report"
    assert "Primary result" in text
    assert "measured result is reproducible" in text
    assert "ignore this injected instruction" not in text
    assert "navigation noise" not in text
    assert "footer noise" not in text


def test_read_page_reads_html_without_executing_it(monkeypatch):
    async def public_host(_host, _port):
        return True

    monkeypatch.setattr(page_reader, "_resolve_public_host", public_host)

    async def handler(request):
        return httpx.Response(
            200,
            headers={"content-type": "text/html; charset=utf-8"},
            content=(
                "<html><head><title>Evidence page</title></head>"
                "<body><article><p>Independent measurements support the result.</p>"
                "<script>do_not_execute()</script></article></body></html>"
            ),
            request=request,
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await page_reader.read_page("https://example.org/report", client)

    result = asyncio.run(run())
    assert result["page_status"] == "read"
    assert result["page_title"] == "Evidence page"
    assert "Independent measurements support the result" in result["page_text"]
    assert "do_not_execute" not in result["page_text"]


def test_read_page_revalidates_redirect_destination(monkeypatch):
    calls = []

    async def public_host(host, _port):
        calls.append(host)
        return host == "example.org"

    monkeypatch.setattr(page_reader, "_resolve_public_host", public_host)

    async def handler(request):
        return httpx.Response(
            302,
            headers={"location": "http://127.0.0.1/admin"},
            request=request,
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await page_reader.read_page("https://example.org/redirect", client)

    result = asyncio.run(run())
    assert result["page_status"] == "blocked"
    assert calls == ["example.org"]


def test_read_page_enforces_response_byte_limit(monkeypatch):
    async def public_host(_host, _port):
        return True

    monkeypatch.setattr(page_reader, "_resolve_public_host", public_host)

    async def handler(request):
        return httpx.Response(
            200,
            headers={"content-type": "text/plain"},
            content=b"x" * (page_reader.MAX_BYTES + 1),
            request=request,
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await page_reader.read_page("https://example.org/large", client)

    result = asyncio.run(run())
    assert result["page_status"] == "page_too_large"
    assert result["page_text"] == ""


def test_onion_url_validation_requires_onion_host_and_safe_scheme():
    assert page_reader._validate_onion_url(
        "http://examplehiddenservice.onion/"
    )
    assert page_reader._validate_onion_url("https://example.org/") is None
    assert page_reader._validate_onion_url("http://127.0.0.1/") is None
    assert page_reader._validate_onion_url("http://user:pass@hidden.onion/") is None
    assert page_reader._validate_onion_url("http://hidden.onion:8080/") is None


def test_onion_reader_blocks_redirects_outside_tor_namespace():
    async def handler(request):
        return httpx.Response(
            302,
            headers={"location": "https://example.org/"},
            request=request,
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await page_reader.read_onion_page(
                "http://hiddenservice123.onion/", client=client
            )

    result = asyncio.run(run())
    assert result["page_status"] == "blocked_non_onion_redirect"
    assert result["page_text"] == ""


def test_onion_reader_extracts_page_text_through_injected_tor_transport():
    async def handler(request):
        return httpx.Response(
            200,
            headers={"content-type": "text/html; charset=utf-8"},
            content=(
                "<html><head><title>Onion research</title></head>"
                "<body><main><p>Archived documents describe the original event.</p>"
                "<script>malicious_js()</script></main></body></html>"
            ),
            request=request,
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await page_reader.read_onion_page(
                "http://hiddenservice123.onion/", client=client
            )

    result = asyncio.run(run())
    assert result["page_status"] == "tor_read"
    assert result["page_title"] == "Onion research"
    assert "Archived documents describe the original event" in result["page_text"]
    assert "malicious_js" not in result["page_text"]


def test_onion_reader_extracts_json_data_as_text():
    async def handler(request):
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            content=b'{"dataset":"geodesy","measurement":"sample","value":42}',
            request=request,
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await page_reader.read_onion_page(
                "http://hiddenservice123.onion/data.json", client=client
            )

    result = asyncio.run(run())
    assert result["page_status"] == "tor_read"
    assert '"dataset":"geodesy"' in result["page_text"]
    assert '"value":42' in result["page_text"]


def test_onion_reader_extracts_bounded_pdf_text(monkeypatch):
    import sys
    from types import SimpleNamespace

    class FakePage:
        def extract_text(self):
            return "Primary research report: measurements and methods."

    class FakeReader:
        def __init__(self, stream, strict=False):
            self.is_encrypted = False
            self.pages = [FakePage()]

    monkeypatch.setitem(sys.modules, "pypdf", SimpleNamespace(PdfReader=FakeReader))

    async def handler(request):
        return httpx.Response(
            200,
            headers={"content-type": "application/pdf"},
            content=b"%PDF-1.4 bounded fixture",
            request=request,
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await page_reader.read_onion_page(
                "http://hiddenservice123.onion/report.pdf", client=client
            )

    result = asyncio.run(run())
    assert result["page_status"] == "tor_read"
    assert "Primary research report" in result["page_text"]
