"""Búsqueda de servicios onion mediante Tor y el índice Ahmia.

Tor es opcional: el módulo permanece inactivo salvo H27_TOR_ENABLED=true.
No descarga ni ejecuta contenido de los sitios encontrados.
"""
import json
import os
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlparse

import httpx

DEFAULT_AHMIA_ONION = (
    "http://juhanurmihxlp77nkq76byazcldy2hlmovfu2epvl5ankdibsot4csyd.onion"
)
USER_AGENT = "H27/2.3 (Tor research client)"
DEFAULT_TOR_SOCKS_URL = "socks5h://127.0.0.1:19050"
TIMEOUT = httpx.Timeout(20.0, connect=10.0)


def _audit_log(http_status=None, form_token_detected=False,
               result_markup_detected=False, onion_url_count=0,
               status="unavailable", error=None, query_attempts=0):
    print(json.dumps({
        "event": "ahmia_search",
        "http_status": http_status,
        "form_token_detected": bool(form_token_detected),
        "result_markup_detected": bool(result_markup_detected),
        "onion_url_count": int(onion_url_count),
        "query_attempts": int(query_attempts),
        "status": status,
        "error": error,
    }, ensure_ascii=False), flush=True)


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
        return {"status": "disabled", "provider": "Tor/Ahmia", "results": [],
                "http_status": None, "form_token_detected": False,
                "result_markup_detected": False, "onion_url_count": 0,
                "query_attempts": 0}

    query = " ".join(str(query or "").split())[:300]
    if not query:
        return {"status": "unavailable", "provider": "Tor/Ahmia", "results": [],
                "http_status": None, "form_token_detected": False,
                "result_markup_detected": False, "onion_url_count": 0,
                "query_attempts": 0}

    proxy = os.getenv("H27_TOR_SOCKS_URL", DEFAULT_TOR_SOCKS_URL).strip()
    http_status = None
    token_detected = False
    result_markup_detected = False
    query_variants = [query]
    if any(term in query.lower() for term in ("seguridad", "ciberseguridad", "informatica")):
        query_variants.extend(["security", "cybersecurity", "infosec"])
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
            for search_query in query_variants:
                attempts_used += 1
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
                results = _normalise_onion_results(combined_rows)
                if results:
                    query_used = search_query
                    break

        results = _normalise_onion_results(combined_rows)
        if results:
            status, error = "ok", None
        elif result_markup_detected:
            status, error = "empty", None
        else:
            status, error = "unavailable", "ahmia_search_markup_unrecognized"
        _audit_log(
            http_status=http_status,
            form_token_detected=token_detected,
            result_markup_detected=result_markup_detected,
            onion_url_count=len(results),
            status=status,
            error=error,
            query_attempts=attempts_used,
        )
        result = {
            "status": status, "provider": "Ahmia/Tor", "results": results,
            "http_status": http_status, "form_token_detected": token_detected,
            "result_markup_detected": result_markup_detected,
            "onion_url_count": len(results), "query_attempts": attempts_used,
            "query_used": query_used,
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
