"""Búsqueda de servicios onion mediante Tor y el índice Ahmia.

Tor es opcional: el módulo permanece inactivo salvo H27_TOR_ENABLED=true.
No descarga ni ejecuta contenido de los sitios encontrados.
"""
import os
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlencode, urlparse

import httpx

DEFAULT_AHMIA_ONION = (
    "http://juhanurmihxlp77nkq76byazcldy2hlmovfu2epvl5ankdibsot4csyd.onion"
)
USER_AGENT = "H27/2.3 (Tor research client)"
TIMEOUT = httpx.Timeout(20.0, connect=12.0)


def tor_enabled():
    return os.getenv("H27_TOR_ENABLED", "false").strip().lower() in {
        "1", "true", "yes", "on"
    }


def _onion_base_url():
    value = os.getenv("H27_AHMIA_ONION_URL", DEFAULT_AHMIA_ONION).strip().rstrip("/")
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("H27_AHMIA_ONION_URL debe ser una URL HTTP(S)")
    if not parsed.hostname.lower().endswith(".onion"):
        raise ValueError("El índice Tor debe utilizar un host .onion")
    return value


def _onion_target(raw_url):
    if not isinstance(raw_url, str):
        return ""
    raw_url = raw_url.strip()
    try:
        parsed = urlparse(raw_url)
    except ValueError:
        return ""
    # Ahmia puede envolver el destino en un parámetro redirect_url.
    if parsed.query:
        redirect = parse_qs(parsed.query).get("redirect_url", [""])[0]
        if redirect:
            raw_url = redirect
            try:
                parsed = urlparse(raw_url)
            except ValueError:
                return ""
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return ""
    return raw_url[:2000] if parsed.hostname.lower().endswith(".onion") else ""


class _AhmiaParser(HTMLParser):
    """Parser tolerante para las filas <li class="result"> de Ahmia."""

    def __init__(self):
        super().__init__()
        self.rows = []
        self._inside_result = False
        self._inside_anchor = False
        self._anchor_depth = 0
        self._current = None
        self._capture_snippet = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = set((attrs.get("class") or "").split())
        if tag == "li" and "result" in classes:
            self._inside_result = True
            self._current = {"title": "", "url": "", "snippet": ""}
        elif self._inside_result and tag == "a" and not self._inside_anchor:
            href = attrs.get("href", "")
            if href:
                self._current["url"] = href
                self._inside_anchor = True
                self._anchor_depth = 1
        elif self._inside_result and tag == "p":
            self._capture_snippet = True

    def handle_endtag(self, tag):
        if self._inside_anchor and tag == "a":
            self._inside_anchor = False
            self._anchor_depth = 0
        if self._inside_result and tag == "li":
            if self._current and self._current.get("url"):
                self.rows.append(self._current)
            self._current = None
            self._inside_result = False
            self._inside_anchor = False
            self._capture_snippet = False
        elif tag == "p":
            self._capture_snippet = False

    def handle_data(self, data):
        if not self._current:
            return
        if self._inside_anchor:
            self._current["title"] += data
        elif self._capture_snippet:
            self._current["snippet"] += data


def _normalise_onion_results(rows, limit=8):
    output, seen = [], set()
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        url = _onion_target(row.get("url") or row.get("link"))
        if not url:
            continue
        key = url.rstrip("/").lower()
        if key in seen:
            continue
        seen.add(key)
        output.append({
            "title": str(row.get("title") or "Servicio onion sin título")[:240],
            "url": url,
            "snippet": str(row.get("snippet") or row.get("content") or "")[:1800],
        })
        if len(output) >= limit:
            break
    return output


async def buscar_tor(query):
    """Devuelve solo destinos .onion. Nunca degrada la búsqueda convencional."""
    if not tor_enabled():
        return {"status": "disabled", "provider": "Tor/Ahmia", "results": []}

    query = " ".join(str(query or "").split())[:300]
    if not query:
        return {"status": "unavailable", "provider": "Tor/Ahmia", "results": []}

    proxy = os.getenv("H27_TOR_SOCKS_URL", "socks5h://127.0.0.1:9050").strip()
    try:
        base = _onion_base_url()
        async with httpx.AsyncClient(
            proxy=proxy,
            timeout=TIMEOUT,
            follow_redirects=True,
            headers={"User-Agent": USER_AGENT},
        ) as client:
            response = await client.get(
                base + "/search/",
                params={"q": query},
            )
            response.raise_for_status()
        parser = _AhmiaParser()
        parser.feed(response.text)
        results = _normalise_onion_results(parser.rows)
        return {
            "status": "ok" if results else "empty",
            "provider": "Ahmia/Tor",
            "results": results,
        }
    except Exception as exc:
        # No incluir URL, consulta ni detalles de red en respuestas públicas.
        return {
            "status": "unavailable",
            "provider": "Ahmia/Tor",
            "results": [],
            "error": type(exc).__name__,
        }
