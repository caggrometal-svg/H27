"""Lectura segura y acotada de páginas públicas para ampliar evidencia.

No ejecuta JavaScript, no descarga archivos binarios y nunca abre destinos .onion
por la conexión pública. Las páginas recuperadas se consideran contenido no confiable.
"""
import asyncio
import ipaddress
import io
import os
import socket
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import httpx

USER_AGENT = "H27/3.1 (public research reader)"
PAGE_TIMEOUT = httpx.Timeout(4.5, connect=2.0)
MAX_BYTES = 1_500_000
MAX_TEXT = 6000
MAX_REDIRECTS = 2
MAX_PDF_PAGES = 4
ALLOWED_CONTENT_TYPES = {
    "text/html", "application/xhtml+xml", "text/plain",
    "application/json", "application/ld+json", "text/json",
    "text/csv", "application/csv", "application/pdf",
}


class _PageTextParser(HTMLParser):
    """Extrae texto visible y título sin ejecutar contenido de la página."""

    HIDDEN = {"script", "style", "noscript", "svg", "iframe", "canvas",
              "template", "form", "nav", "footer"}
    BLOCKS = {"p", "div", "section", "article", "main", "h1", "h2", "h3",
              "h4", "li", "blockquote", "pre", "br"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.title_parts = []
        self._hidden = 0
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in self.HIDDEN:
            self._hidden += 1
        if tag == "title":
            self._in_title = True
        if not self._hidden and tag in self.BLOCKS:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag == "title":
            self._in_title = False
        if tag in self.HIDDEN and self._hidden:
            self._hidden -= 1
        if not self._hidden and tag in self.BLOCKS:
            self.parts.append(" ")

    def handle_data(self, data):
        if self._hidden:
            return
        value = " ".join(str(data or "").split())
        if not value:
            return
        if self._in_title:
            self.title_parts.append(value)
        else:
            self.parts.append(value)

    def result(self):
        title = " ".join(self.title_parts).strip()[:240]
        text = " ".join(" ".join(self.parts).split())[:MAX_TEXT]
        return title, text




def _extract_pdf_text(raw):
    """Extrae texto de un PDF pequeño; no realiza OCR ni descarga recursos."""
    try:
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(raw), strict=False)
        if reader.is_encrypted:
            return "", "", "pdf_encrypted"
        parts = []
        for index in range(min(len(reader.pages), MAX_PDF_PAGES)):
            try:
                parts.append(reader.pages[index].extract_text() or "")
            except Exception:
                continue
            if sum(len(part) for part in parts) >= MAX_TEXT:
                break
        text = " ".join(" ".join(parts).split())[:MAX_TEXT]
        return "", text, "ok" if text else "pdf_no_text"
    except Exception:
        return "", "", "pdf_parse_error"


def _validate_public_url(url):
    try:
        parsed = urlparse(str(url or "").strip())
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            return None
        if parsed.username or parsed.password:
            return None
        if parsed.hostname.lower().endswith(".onion"):
            return None
        if parsed.port not in (None, 80, 443):
            return None
        host = parsed.hostname.rstrip(".").lower()
        if host in {"localhost"} or host.endswith((".localhost", ".local", ".internal")):
            return None
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            address = None
        if address and not address.is_global:
            return None
        return parsed
    except (TypeError, ValueError):
        return None


async def _resolve_public_host(host, port):
    try:
        records = await asyncio.wait_for(
            asyncio.to_thread(socket.getaddrinfo, host, port, type=socket.SOCK_STREAM),
            timeout=2.0,
        )
    except (OSError, asyncio.TimeoutError):
        return False
    addresses = {record[4][0] for record in records}
    if not addresses:
        return False
    try:
        return all(ipaddress.ip_address(address).is_global for address in addresses)
    except ValueError:
        return False


async def read_page(url, client=None):
    """Lee texto de una página pública con controles SSRF, tamaño y redirección."""
    current = str(url or "")
    owns_client = client is None
    if owns_client:
        client = httpx.AsyncClient(
            timeout=PAGE_TIMEOUT,
            follow_redirects=False,
            trust_env=False,
            headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/pdf,application/json,text/csv,text/plain;q=0.9"},
        )
    try:
        for redirect_count in range(MAX_REDIRECTS + 1):
            parsed = _validate_public_url(current)
            if not parsed:
                return {"page_status": "blocked", "page_text": ""}
            port = parsed.port or (443 if parsed.scheme == "https" else 80)
            if not await _resolve_public_host(parsed.hostname, port):
                return {"page_status": "blocked", "page_text": ""}
            async with client.stream("GET", current, follow_redirects=False) as response:
                if response.status_code in {301, 302, 303, 307, 308}:
                    location = response.headers.get("location")
                    if not location or redirect_count >= MAX_REDIRECTS:
                        return {"page_status": "redirect_limit", "page_text": ""}
                    current = urljoin(str(response.url), location)
                    continue
                response.raise_for_status()
                content_type = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
                if content_type not in ALLOWED_CONTENT_TYPES:
                    return {"page_status": "unsupported_content_type", "page_text": ""}
                content_length = response.headers.get("content-length")
                if content_length:
                    try:
                        if int(content_length) > MAX_BYTES:
                            return {"page_status": "page_too_large", "page_text": ""}
                    except ValueError:
                        pass
                raw = bytearray()
                async for chunk in response.aiter_bytes():
                    raw.extend(chunk)
                    if len(raw) > MAX_BYTES:
                        return {"page_status": "page_too_large", "page_text": ""}
                final_url = str(response.url)
                raw_body = bytes(raw)
                encoding = response.encoding or "utf-8"
                body = raw_body.decode(encoding, errors="replace") if content_type != "application/pdf" else ""
            if content_type == "application/pdf":
                title, text, pdf_status = await asyncio.wait_for(
                    asyncio.to_thread(_extract_pdf_text, raw_body), timeout=3.0
                )
                if pdf_status != "ok":
                    return {"page_status": pdf_status, "page_text": "", "page_url": final_url}
            elif content_type in {"text/plain", "application/json", "application/ld+json", "text/json", "text/csv", "application/csv"}:
                title, text = "", " ".join(body.split())[:MAX_TEXT]
            else:
                parser = _PageTextParser()
                parser.feed(body)
                title, text = parser.result()
            return {
                "page_status": "read" if text else "empty",
                "page_title": title,
                "page_text": text,
                "page_url": final_url,
                "page_content_type": content_type,
            }
        return {"page_status": "redirect_limit", "page_text": ""}
    except (httpx.HTTPError, UnicodeError, ValueError, OSError, asyncio.TimeoutError) as exc:
        return {"page_status": "error", "page_error": type(exc).__name__, "page_text": ""}
    finally:
        if owns_client:
            await client.aclose()

async def enrich_pages(rows, limit=4):
    """Amplía solo resultados web públicos; los fallos individuales no abortan la búsqueda."""
    candidates = [
        row for row in (rows or [])
        if isinstance(row, dict) and _validate_public_url(row.get("url"))
    ][:max(0, min(int(limit), 4))]
    if not candidates:
        return rows or []
    async with httpx.AsyncClient(
        timeout=PAGE_TIMEOUT,
        follow_redirects=False,
        trust_env=False,
        headers={"User-Agent": USER_AGENT, "Accept": "text/html,text/plain;q=0.9"},
        limits=httpx.Limits(max_connections=4, max_keepalive_connections=2),
    ) as client:
        results = await asyncio.gather(
            *(read_page(row.get("url"), client=client) for row in candidates),
            return_exceptions=True,
        )
    by_url = {}
    for row, result in zip(candidates, results):
        if isinstance(result, Exception):
            by_url[row.get("url")] = {"page_status": "error", "page_error": type(result).__name__, "page_text": ""}
        else:
            by_url[row.get("url")] = result
    enriched = []
    for row in rows or []:
        item = dict(row)
        item.update(by_url.get(item.get("url"), {}))
        enriched.append(item)
    return enriched


def _validate_onion_url(url):
    try:
        parsed = urlparse(str(url or "").strip())
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            return None
        if parsed.username or parsed.password:
            return None
        if not parsed.hostname.lower().endswith(".onion"):
            return None
        if parsed.port not in (None, 80, 443):
            return None
        return parsed
    except (TypeError, ValueError):
        return None


async def read_onion_page(url, client=None):
    """Lee texto .onion exclusivamente mediante el proxy SOCKS local de Tor."""
    current = str(url or "")
    owns_client = client is None
    if owns_client:
        from tor_search import DEFAULT_TOR_SOCKS_URL, tor_enabled
        if not tor_enabled():
            return {"page_status": "tor_disabled", "page_text": ""}
        proxy = os.getenv("H27_TOR_SOCKS_URL", DEFAULT_TOR_SOCKS_URL).strip()
        client = httpx.AsyncClient(
            proxy=proxy,
            timeout=httpx.Timeout(7.0, connect=4.0),
            follow_redirects=False,
            trust_env=False,
            headers={"User-Agent": USER_AGENT, "Accept": "text/html,text/plain;q=0.9"},
        )
    try:
        for redirect_count in range(MAX_REDIRECTS + 1):
            parsed = _validate_onion_url(current)
            if not parsed:
                return {"page_status": "blocked_non_onion_redirect", "page_text": ""}
            async with client.stream("GET", current, follow_redirects=False) as response:
                if response.status_code in {301, 302, 303, 307, 308}:
                    location = response.headers.get("location")
                    if not location or redirect_count >= MAX_REDIRECTS:
                        return {"page_status": "redirect_limit", "page_text": ""}
                    current = urljoin(str(response.url), location)
                    continue
                response.raise_for_status()
                content_type = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
                if content_type not in ALLOWED_CONTENT_TYPES:
                    return {"page_status": "unsupported_content_type", "page_text": ""}
                content_length = response.headers.get("content-length")
                if content_length:
                    try:
                        if int(content_length) > MAX_BYTES:
                            return {"page_status": "page_too_large", "page_text": ""}
                    except ValueError:
                        pass
                raw = bytearray()
                async for chunk in response.aiter_bytes():
                    raw.extend(chunk)
                    if len(raw) > MAX_BYTES:
                        return {"page_status": "page_too_large", "page_text": ""}
                final_url = str(response.url)
                raw_body = bytes(raw)
                encoding = response.encoding or "utf-8"
                body = raw_body.decode(encoding, errors="replace") if content_type != "application/pdf" else ""
            if content_type == "application/pdf":
                title, text, pdf_status = await asyncio.wait_for(
                    asyncio.to_thread(_extract_pdf_text, raw_body), timeout=3.0
                )
                if pdf_status != "ok":
                    return {"page_status": pdf_status, "page_text": "", "page_url": final_url}
            elif content_type in {"text/plain", "application/json", "application/ld+json", "text/json", "text/csv", "application/csv"}:
                title, text = "", " ".join(body.split())[:MAX_TEXT]
            else:
                parser = _PageTextParser()
                parser.feed(body)
                title, text = parser.result()
            return {
                "page_status": "tor_read" if text else "empty",
                "page_title": title,
                "page_text": text,
                "page_url": final_url,
                "page_content_type": content_type,
            }
        return {"page_status": "redirect_limit", "page_text": ""}
    except (httpx.HTTPError, UnicodeError, ValueError, OSError, asyncio.TimeoutError) as exc:
        return {"page_status": "tor_error", "page_error": type(exc).__name__, "page_text": ""}
    finally:
        if owns_client:
            await client.aclose()


async def enrich_onion_pages(rows, limit=2):
    """Amplía hasta dos resultados onion solo a través de Tor."""
    from tor_search import DEFAULT_TOR_SOCKS_URL, _probe_socks, tor_enabled

    if not tor_enabled():
        return rows or []
    proxy = os.getenv("H27_TOR_SOCKS_URL", DEFAULT_TOR_SOCKS_URL).strip()
    if await _probe_socks(proxy) != "active":
        return rows or []
    candidates = [
        row for row in (rows or [])
        if isinstance(row, dict) and _validate_onion_url(row.get("url"))
    ][:max(0, min(int(limit), 2))]
    if not candidates:
        return rows or []
    async with httpx.AsyncClient(
        proxy=proxy,
        timeout=httpx.Timeout(7.0, connect=4.0),
        follow_redirects=False,
        trust_env=False,
        headers={"User-Agent": USER_AGENT, "Accept": "text/html,text/plain;q=0.9"},
        limits=httpx.Limits(max_connections=2, max_keepalive_connections=1),
    ) as client:
        results = await asyncio.gather(
            *(read_onion_page(row.get("url"), client=client) for row in candidates),
            return_exceptions=True,
        )
    by_url = {}
    for row, result in zip(candidates, results):
        if isinstance(result, Exception):
            by_url[row.get("url")] = {"page_status": "tor_error", "page_error": type(result).__name__, "page_text": ""}
        else:
            by_url[row.get("url")] = result
    enriched = []
    for row in rows or []:
        item = dict(row)
        item.update(by_url.get(item.get("url"), {}))
        enriched.append(item)
    return enriched


async def enrich_all_pages(rows, public_limit=4, onion_limit=2):
    """Lee fuentes públicas y onion en paralelo, manteniendo separados sus transportes."""
    public_rows, onion_rows = await asyncio.gather(
        enrich_pages(rows, limit=public_limit),
        enrich_onion_pages(rows, limit=onion_limit),
    )
    onion_by_url = {
        row.get("url"): row for row in onion_rows
        if row.get("page_status") in {"tor_read", "tor_error", "blocked_non_onion_redirect"}
    }
    combined = []
    for row in public_rows:
        item = dict(row)
        tor_item = onion_by_url.get(item.get("url"))
        if tor_item:
            item.update({
                key: tor_item[key] for key in (
                    "page_status", "page_title", "page_text", "page_url",
                    "page_content_type", "page_error",
                ) if key in tor_item
            })
        combined.append(item)
    return combined
