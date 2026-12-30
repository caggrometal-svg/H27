"""Búsqueda de servicios onion mediante Tor y el índice Ahmia.

Tor es opcional: el módulo permanece inactivo salvo H27_TOR_ENABLED=true.
No descarga ni ejecuta contenido de los sitios encontrados.
"""
import asyncio
import json
import os
import re
import unicodedata
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlparse

import httpx

DEFAULT_AHMIA_ONION = (
    "http://juhanurmihxlp77nkq76byazcldy2hlmovfu2epvl5ankdibsot4csyd.onion"
)
USER_AGENT = "H27/2.3 (Tor research client)"
DEFAULT_TOR_SOCKS_URL = "socks5h://127.0.0.1:19050"
TIMEOUT = httpx.Timeout(3.5, connect=1.5, read=3.0, write=2.0, pool=1.5)


def _audit_log(http_status=None, form_token_detected=False,
               result_markup_detected=False, onion_url_count=0,
               status="unavailable", error=None, query_attempts=0,
               query_exact=None, socks_status=None):
    print(json.dumps({
        "event": "ahmia_search",
        "http_status": http_status,
        "form_token_detected": bool(form_token_detected),
        "result_markup_detected": bool(result_markup_detected),
        "onion_url_count": int(onion_url_count),
        "query_attempts": int(query_attempts),
        "query_exact": query_exact,
        "socks_status": socks_status,
        "status": status,
        "error": error,
    }, ensure_ascii=False), flush=True)


_STOPWORDS = set("""
a al algo algunas algunos ante antes como con contra cual cuando de del desde
donde dos el ella ellas ellos en entre era es esa ese esta este esto fue ha han
hasta hay la las le les lo los mas me mi mis mucho muy ni no o para pero por
porque que quien se sin sobre su sus te tiene un una uno y ya busca buscar
servicio servicios oculto ocultos relacionado relacionados sobre acerca
""".split())


def _clean_ahmia_query(query):
    value = unicodedata.normalize("NFKD", str(query or "").lower())
    value = "".join(c for c in value if not unicodedata.combining(c))
    words = re.findall(r"[a-z0-9]{3,}", value)
    return " ".join(word for word in words if word not in _STOPWORDS)


async def log_tor_startup_status():
    if not tor_enabled():
        status = "disabled"
    else:
        proxy = os.getenv("H27_TOR_SOCKS_URL", DEFAULT_TOR_SOCKS_URL).strip()
        status = await _probe_socks(proxy)
    print(json.dumps({
        "event": "tor_startup_status",
        "enabled": tor_enabled(),
        "socks_status": status,
    }), flush=True)
    return status


async def _probe_socks(proxy):
    try:
        parsed = urlparse(proxy)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or 0
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port), timeout=1.5
        )
        writer.write(b"\x05\x01\x00")
        await writer.drain()
        greeting = await asyncio.wait_for(reader.readexactly(2), timeout=1.5)
        writer.close()
        await writer.wait_closed()
        return "active" if greeting == b"\x05\x00" else "invalid_socks_handshake"
    except Exception:
        return "unreachable"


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
    """Parser para los resultados y el token oculto del formulario de Ahmia."""

    def __init__(self):
        super().__init__()
        self.rows = []
        self.token_name = ""
        self.token_value = ""
        self._inside_result = False
        self._inside_anchor = False
        self._inside_search_form = False
        self._current = None
        self._capture_snippet = False
        self.result_markup_detected = False
        self.explicit_no_results = False
        self.page_text = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = set((attrs.get("class") or "").split())
        element_id = (attrs.get("id") or "").lower()
        if element_id in {"totalresults", "searchresults", "results", "didyoumean", "noresults"}:
            self.result_markup_detected = True
        if tag == "form" and attrs.get("id") == "searchForm":
            self._inside_search_form = True
        if tag == "input" and self._inside_search_form and attrs.get("type", "").lower() == "hidden":
            if not self.token_name and attrs.get("name") and attrs.get("value"):
                self.token_name = attrs["name"]
                self.token_value = attrs["value"]
        if tag == "li" and "result" in classes:
            self.result_markup_detected = True
            self._inside_result = True
            self._current = {"title": "", "url": "", "snippet": ""}
        elif self._inside_result and tag == "a" and not self._inside_anchor:
            href = attrs.get("href", "")
            if href:
                self._current["url"] = href
                self._inside_anchor = True
        elif self._inside_result and tag == "p":
            self._capture_snippet = True

    def handle_endtag(self, tag):
        if tag == "form":
            self._inside_search_form = False
        if self._inside_anchor and tag == "a":
            self._inside_anchor = False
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
        if data and data.strip():
            self.page_text.append(data.strip())
            lowered = data.lower()
            if any(marker in lowered for marker in (
                "no results found", "couldn't find results", "no results", "no se encontraron resultados",
                "sin resultados",
            )):
                self.explicit_no_results = True
        if not self._current:
            return
        if self._inside_anchor:
            self._current["title"] += data
        elif self._capture_snippet:
            self._current["snippet"] += data


def _normalise_onion_results(rows, limit=32):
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
        return {"status": "disabled", "provider": "Tor/Ahmia", "results": [],
                "http_status": None, "form_token_detected": False,
                "result_markup_detected": False, "onion_url_count": 0,
                "query_attempts": 0}

    original_query = " ".join(str(query or "").split())[:300]
    query = _clean_ahmia_query(original_query)[:300]
    if not query:
        return {"status": "unavailable", "provider": "Tor/Ahmia", "results": [],
                "http_status": None, "form_token_detected": False,
                "result_markup_detected": False, "onion_url_count": 0,
                "query_attempts": 0}

    proxy = os.getenv("H27_TOR_SOCKS_URL", DEFAULT_TOR_SOCKS_URL).strip()
    http_status = None
    token_detected = False
    result_markup_detected = False
    query_variants = [query] if query else []
    lowered = query.lower()
    if any(term in lowered for term in ("seguridad", "ciberseguridad", "informatica")):
        query_variants.extend([
            "cybersecurity", "information security", "vulnerability research",
        ])
    query_variants = list(dict.fromkeys(q for q in query_variants if q))
    try:
        parsed_proxy = urlparse(proxy)
        proxy_port = parsed_proxy.port
    except ValueError:
        proxy_port = None
        parsed_proxy = urlparse("")
    if (parsed_proxy.scheme not in {"socks5", "socks5h"}
            or parsed_proxy.hostname not in {"127.0.0.1", "localhost", "::1"}
            or not proxy_port):
        error = "invalid_local_socks_proxy"
        _audit_log(error=error)
        return {
            "status": "unavailable", "provider": "Ahmia/Tor",
            "results": [], "error": error, "http_status": None,
            "form_token_detected": False, "result_markup_detected": False,
            "onion_url_count": 0, "query_attempts": 0,
        }
    socks_status = await _probe_socks(proxy)
    _audit_log(query_exact=query, socks_status=socks_status,
               status="connecting" if socks_status == "active" else "unavailable",
               error=None if socks_status == "active" else "tor_socks_unreachable")
    if socks_status != "active":
        socks_error = ("tor_socks_unreachable" if socks_status == "unreachable"
                       else "tor_socks_invalid_handshake")
        return {
            "status": "unavailable", "provider": "Ahmia/Tor", "results": [],
            "error": socks_error, "http_status": None,
            "form_token_detected": False, "result_markup_detected": False,
            "onion_url_count": 0, "query_attempts": 0,
        }
    try:
        base = _onion_base_url()
        async with httpx.AsyncClient(
            proxy=proxy,
            timeout=TIMEOUT,
            follow_redirects=True,
            headers={"User-Agent": USER_AGENT},
        ) as client:
            landing = await client.get(base + "/")
            http_status = landing.status_code
            landing.raise_for_status()
            token_parser = _AhmiaParser()
            token_parser.feed(landing.text)
            token_detected = bool(token_parser.token_name and token_parser.token_value)
            if not token_detected:
                error = "ahmia_homepage_markup_changed"
                _audit_log(
                    http_status=http_status,
                    form_token_detected=False,
                    result_markup_detected=token_parser.result_markup_detected,
                    onion_url_count=0,
                    status="unavailable",
                    error=error,
                )
                return {
                    "status": "unavailable", "provider": "Ahmia/Tor",
                    "results": [], "error": error, "http_status": http_status,
                    "form_token_detected": False,
                    "result_markup_detected": token_parser.result_markup_detected,
                    "onion_url_count": 0, "query_attempts": 0,
                }

            combined_rows = []
            attempts_used = 0
            query_used = ""
            query_succeeded = False
            query_errors = []
            for search_query in query_variants:
                attempts_used += 1
                _audit_log(query_exact=search_query, socks_status=socks_status,
                           status="query_sent", query_attempts=attempts_used)
                try:
                    response = await client.get(
                        base + "/search/",
                        params={"q": search_query, token_parser.token_name: token_parser.token_value},
                    )
                    http_status = response.status_code
                    response.raise_for_status()
                    parser = _AhmiaParser()
                    parser.feed(response.text)
                    result_markup_detected = result_markup_detected or parser.result_markup_detected
                    combined_rows.extend(parser.rows)
                    query_used = search_query
                    query_succeeded = True
                except (httpx.HTTPError, asyncio.TimeoutError) as exc:
                    query_errors.append(type(exc).__name__)
                    _audit_log(
                        http_status=http_status,
                        form_token_detected=token_detected,
                        result_markup_detected=result_markup_detected,
                        onion_url_count=len(combined_rows),
                        query_attempts=attempts_used,
                        query_exact=search_query,
                        socks_status=socks_status,
                        status="query_error",
                        error=type(exc).__name__,
                    )
                    continue

        results = _normalise_onion_results(combined_rows)
        if results:
            status, error = "ok", None
        elif query_succeeded and result_markup_detected:
            status, error = "empty", None
        elif query_succeeded:
            status, error = "unavailable", "ahmia_search_markup_unrecognized"
        else:
            status, error = "unavailable", "ahmia_all_queries_failed"
        _audit_log(
            http_status=http_status,
            form_token_detected=token_detected,
            result_markup_detected=result_markup_detected,
            onion_url_count=len(results),
            status=status,
            error=error,
            query_attempts=attempts_used,
            query_exact=query_used or (query_variants[-1] if query_variants else ""),
            socks_status=socks_status,
        )
        result = {
            "status": status, "provider": "Ahmia/Tor", "results": results,
            "http_status": http_status, "form_token_detected": token_detected,
            "result_markup_detected": result_markup_detected,
            "onion_url_count": len(results), "query_attempts": attempts_used,
            "query_used": query_used,
            "query_exact": query_used,
            "query_error_count": len(query_errors),
            "socks_status": socks_status,
        }
        if error:
            result["error"] = error
        return result
    except Exception as exc:
        error = type(exc).__name__
        _audit_log(
            http_status=http_status,
            form_token_detected=token_detected,
            result_markup_detected=result_markup_detected,
            onion_url_count=0,
            status="unavailable",
            error=error,
        )
        return {
            "status": "unavailable",
            "provider": "Ahmia/Tor",
            "results": [],
            "error": error,
            "http_status": http_status,
            "form_token_detected": token_detected,
            "result_markup_detected": result_markup_detected,
            "onion_url_count": 0,
            "query_attempts": 0,
        }
