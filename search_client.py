"""Búsqueda web dual: Internet convencional + índice onion opcional por Tor."""
import asyncio
import contextvars
import json
import os
import re
import unicodedata
import time
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from urllib.parse import urlparse

import httpx

from tor_search import buscar_tor, tor_enabled

URL = "https://api.clawifi.dev/mcp"
USER_AGENT = "H27/2.2 (+https://h27.onrender.com; public research client)"
TIMEOUT = httpx.Timeout(12.0, connect=6.0)
TOR_SEARCH_BUDGET_SECONDS = 26.0
REQUEST_ID = contextvars.ContextVar("h27_search_request_id", default="-")


def set_request_id(value):
    return REQUEST_ID.set(str(value or "-"))


def reset_request_id(token):
    REQUEST_ID.reset(token)


def _provider_log(provider, started, results=None, status="ok", error_type=None, extra=None):
    record = {
        "event": "search_provider_result",
        "request_id": REQUEST_ID.get(),
        "provider": provider,
        "latency_ms": round((time.monotonic() - started) * 1000),
        "source_count": len(results or []),
        "status": status,
        "error_type": error_type,
    }
    if extra:
        record.update(extra)
    print(json.dumps(record, ensure_ascii=False), flush=True)


async def _observed(provider, operation):
    started = time.monotonic()
    try:
        rows = await operation
        _provider_log(provider, started, rows, "ok")
        return rows
    except Exception as exc:
        response = getattr(exc, "response", None)
        extra = {"http_status": getattr(response, "status_code", None)} if response is not None else None
        _provider_log(provider, started, [], "error", type(exc).__name__, extra=extra)
        raise


SEARCH_STOPWORDS = set("""
a al algo algunas algunos ante antes como con contra cual cuando de del desde donde
dos el ella ellas ellos en entre era eres es esa esas ese esta estaba estado estas este
esto fue fueron ha habia han hasta hay la las le les lo los mas me mi mis mucha muchas
mucho muchos muy nada ni no nos o os otra otras otro otros para pero poca poco por
porque que quien se sea ser si sin sobre su sus te tiene tienen toda todas todo todos
tu tus un una unas uno unos y ya busca buscar buscame buscame dame muestra muestrame
consulta consultar investiga investigar revisa revisar fuentes fuente verificables
verificable informacion información evidencia documental enlaces referencias referencias
sitio sitios oficial oficiales documentacion documentación primaria analisis análisis
independiente critica crítica experiencia usuarios resultado resultados
""".split())


def _query_terms(query):
    value = unicodedata.normalize("NFKD", str(query or "").lower())
    value = "".join(char for char in value if not unicodedata.combining(char))
    tokens = re.findall(r"[a-z0-9]{3,}", value)
    if {"tierra", "plana"}.issubset(set(tokens)):
        return [
            {"tierra", "earth", "planet"},
            {"forma", "shape", "spherical", "esferica", "esferoide",
             "oblate", "spheroid", "geoide", "geoid", "geodesy",
             "geodesia", "curvature", "curvatura"},
        ]
    aliases = {
        "buscador": {"buscador", "search", "engine"},
        "servicios": {"servicios", "services"},
        "ocultos": {"ocultos", "hidden"},
        "onion": {"onion", "tor"},
        "tierra": {"tierra", "earth", "planet"},
        "plana": {"plana", "flat", "spherical", "esferica", "esferoide", "oblate", "spheroid", "geoide", "geoid", "geodesy", "geodesia", "curvature", "curvatura"},
    }
    concepts = []
    adn_groups = [
        {"adn", "dna"},
        {"acido", "acid", "desoxirribonucleico", "deoxyribonucleic"},
        {"genetic", "genetics", "genetica"},
    ]
    for token in tokens:
        if token in SEARCH_STOPWORDS:
            continue
        if token in {"adn", "dna"}:
            for group in adn_groups:
                if group not in concepts:
                    concepts.append(group)
        else:
            concepts.append(aliases.get(token, {token}))
    return concepts


def _filter_relevant(items, query):
    """Exige coincidencia textual en título o descripción; nunca usa la URL."""
    concepts = _query_terms(query)
    if not concepts:
        # A query made only of instructions/stopwords has no topic to validate.
        # Returning every provider result would surface unrelated pages as answers.
        return []
    relevant = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        haystack = " ".join(str(item.get(key) or "") for key in ("title", "snippet", "description"))
        haystack = unicodedata.normalize("NFKD", haystack.lower())
        haystack = "".join(char for char in haystack if not unicodedata.combining(char))
        matched = 0
        for variants in concepts:
            if any(re.search(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])", haystack)
                   for term in variants):
                matched += 1
        # Queries of one or two concepts must not lose useful results because
        # an index translates only one of the terms or uses a close synonym.
        required = 2 if re.search(r"\btierra\b.*\bplana\b", str(query), re.I) else 1 if len(concepts) <= 2 else 2
        if matched >= required:
            relevant.append(item)
    return relevant


def _items(value):
    """Extrae resultados de respuestas JSON, MCP structuredContent y bloques text."""
    if isinstance(value, dict):
        for key in ("results", "items"):
            if isinstance(value.get(key), list):
                return value[key]
        for key in ("structuredContent", "result", "data"):
            if key in value:
                found = _items(value[key])
                if found:
                    return found
        for block in value.get("content", []) or []:
            if isinstance(block, dict) and isinstance(block.get("text"), str):
                try:
                    found = _items(json.loads(block["text"]))
                    if found:
                        return found
                except (ValueError, TypeError):
                    continue
    if isinstance(value, list):
        return value
    return []


def _norm(items):
    out, seen = [], set()
    for item in items or []:
        if not isinstance(item, dict):
            continue
        raw_url = item.get("url") or item.get("link")
        if not isinstance(raw_url, str):
            continue
        try:
            parsed = urlparse(raw_url.strip())
        except ValueError:
            continue
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            continue
        url = raw_url.strip()[:2000]
        key = url.rstrip("/").lower()
        if key in seen:
            continue
        seen.add(key)
        out.append({
            "title": str(item.get("title") or "Fuente sin título")[:240],
            "url": url,
            "snippet": str(item.get("snippet") or item.get("description") or item.get("content") or "")[:1800],
        })
        if len(out) >= 8:
            break
    return out


def _parse_mcp_response(response):
    try:
        return response.json()
    except ValueError:
        events = []
        for line in response.text.splitlines():
            if line.startswith("data:"):
                raw = line[5:].strip()
                if raw and raw != "[DONE]":
                    try:
                        events.append(json.loads(raw))
                    except ValueError:
                        continue
        if events:
            return events[-1]
        raise RuntimeError("MCP devolvió una respuesta no interpretable")


def _clawifi_raise_for_status(response, stage, started, auth_header_sent=False):
    try:
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        _provider_log(
            "Clawifi", started, [], "http_error", type(exc).__name__,
            extra={"stage": stage, "http_status": response.status_code,
                   "authorization_header_sent": bool(auth_header_sent)},
        )
        raise


def _clawifi_headers(auth_key):
    """Construye cabeceras MCP sin registrar ni exponer el secreto."""
    key = str(auth_key or "").strip()
    if not key:
        return {
            "User-Agent": USER_AGENT,
            "Accept": "application/json, text/event-stream",
        }
    return {
        "User-Agent": USER_AGENT,
        "Accept": "application/json, text/event-stream",
        "Authorization": f"Bearer {key}",
    }


async def _clawifi(query):
    """Cliente MCP Streamable HTTP: negociación, sesión y versión de protocolo."""
    started = time.monotonic()
    auth_key = os.getenv("CLAWIFI_API_KEY", "").strip()
    headers = _clawifi_headers(auth_key)
    auth_header_sent = bool(headers.get("Authorization"))
    if not auth_header_sent:
        _provider_log("Clawifi", started, [], "configuration_error",
                      "MissingConfiguration", extra={
                          "error": "CLAWIFI_API_KEY no definida",
                          "authorization_header_sent": False,
                      })
        raise RuntimeError("CLAWIFI_API_KEY no definida")
    _provider_log("Clawifi", started, [], "request_start",
                  extra={"authorization_header_sent": auth_header_sent})
    async with httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=True) as client:
        base_headers = dict(headers)
        init = await client.post(URL, headers=base_headers, json={
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "H27", "version": "2.2"},
            },
        })
        _clawifi_raise_for_status(init, "initialize", started, auth_header_sent)
        initialized = _parse_mcp_response(init)
        if initialized.get("error"):
            raise RuntimeError("falló la inicialización MCP")
        headers = {
            **base_headers,
            "MCP-Protocol-Version": "2024-11-05",
        }
        session_id = init.headers.get("mcp-session-id")
        if session_id:
            headers["mcp-session-id"] = session_id

        notice = await client.post(URL, headers=headers, json={
            "jsonrpc": "2.0", "method": "notifications/initialized", "params": {},
        })
        if notice.status_code not in (200, 202, 204):
            _clawifi_raise_for_status(notice, "initialized_notification", started, bool(auth_key))

        response = await client.post(URL, headers=headers, json={
            "jsonrpc": "2.0", "id": 2, "method": "tools/call",
            "params": {"name": "search_free", "arguments": {"query": query}},
        })
        _clawifi_raise_for_status(response, "tools_call", started, bool(auth_key))
        payload = _parse_mcp_response(response)
        if payload.get("error"):
            raise RuntimeError("el buscador MCP rechazó la consulta")
        result = payload.get("result", payload)
        if isinstance(result, dict) and result.get("isError"):
            raise RuntimeError("la herramienta MCP informó un error")
        return _norm(_items(result))


async def _webrouter(query):
    def run():
        from web_router import WebRouter
        with WebRouter() as router:
            response = router.search(query, max_results=8, timeout=12)
            rows = getattr(response, "results", None) or []
            return _norm([{
                "title": getattr(row, "title", ""),
                "url": getattr(row, "url", ""),
                "snippet": getattr(row, "description", ""),
            } for row in rows])
    return await asyncio.wait_for(asyncio.to_thread(run), timeout=15)


class _DuckDuckGoParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.results = []
        self.current = None
        self.capture = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = set((attrs.get("class") or "").split())
        if tag == "a" and classes.intersection({"result__a", "result-link"}):
            self.current = {"title": "", "url": attrs.get("href", ""), "snippet": ""}
            self.results.append(self.current)
            self.capture = "title"
        elif self.current is not None and classes.intersection({"result__snippet", "result-snippet"}):
            self.capture = "snippet"

    def handle_endtag(self, tag):
        if tag == "a" and self.capture == "title":
            self.capture = None
        elif tag in ("a", "td", "div") and self.capture == "snippet":
            self.capture = None

    def handle_data(self, data):
        if self.current is not None and self.capture:
            self.current[self.capture] += data


async def _duckduckgo(query, client):
    """Una única tentativa breve: DuckDuckGo no debe bloquear el fallback."""
    started = time.monotonic()
    url = "https://html.duckduckgo.com/html/"
    try:
        response = await client.get(
            url,
            params={"q": query},
            timeout=httpx.Timeout(3.5, connect=1.2),
            headers={"User-Agent": USER_AGENT},
        )
        if response.status_code == 202:
            _provider_log(
                "DuckDuckGo", started, [], "rejected_202",
                extra={"http_status": response.status_code, "attempt": 1,
                       "endpoint": url},
            )
            return []
        response.raise_for_status()
        parser = _DuckDuckGoParser()
        parser.feed(response.text)
        rows = _norm(parser.results)
        _provider_log(
            "DuckDuckGo", started, rows, "ok",
            extra={"http_status": response.status_code, "attempt": 1,
                   "endpoint": url},
        )
        return rows
    except (httpx.TimeoutException, httpx.TransportError) as exc:
        _provider_log(
            "DuckDuckGo", started, [], "failed_fast", type(exc).__name__,
            extra={"attempt": 1, "endpoint": url},
        )
        return []
    except Exception as exc:
        _provider_log(
            "DuckDuckGo", started, [], "error", type(exc).__name__,
            extra={"attempt": 1, "endpoint": url},
        )
        return []


async def _bing_rss(query, client):
    started = time.monotonic()
    response = await client.get(
        "https://www.bing.com/search",
        params={"format": "rss", "q": query},
        headers={"User-Agent": USER_AGENT},
    )
    response.raise_for_status()
    root = ET.fromstring(response.text)
    rows = []
    for node in root.findall(".//item"):
        rows.append({
            "title": node.findtext("title", default=""),
            "url": node.findtext("link", default=""),
            "snippet": node.findtext("description", default=""),
        })
    results = _norm(rows)
    _provider_log("Bing RSS", started, results, "ok",
                  extra={"http_status": response.status_code,
                         "redirect_count": len(response.history),
                         "final_url": str(response.url)})
    return results


async def _public_fallback(query):
    """Dos índices públicos independientes; no requieren claves ni cookies."""
    async with (
        httpx.AsyncClient(
            transport=httpx.AsyncHTTPTransport(local_address="0.0.0.0"),
            timeout=TIMEOUT,
            follow_redirects=True,
            headers={"User-Agent": USER_AGENT},
        ) as ddg_client,
        httpx.AsyncClient(
            timeout=TIMEOUT,
            follow_redirects=True,
            headers={"User-Agent": USER_AGENT},
        ) as bing_client,
    ):
        tasks = [
            asyncio.wait_for(_duckduckgo(query, ddg_client), timeout=4),
            asyncio.wait_for(
                _observed("Bing RSS", _bing_rss(query, bing_client)), timeout=15
            ),
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)
    combined, providers = [], []
    for provider, result in zip(("DuckDuckGo", "Bing RSS"), results):
        if isinstance(result, Exception):
            continue
        if result:
            providers.append(provider)
            combined.extend(result)
    return _norm(combined), "+".join(providers) or "none"


async def _buscar_una(query, relevance_query=None, clawifi_fn=None,
                     skip_clawifi=False, skip_webrouter=False):
    """Agrega proveedores en paralelo; un índice no puede monopolizar la búsqueda."""
    relevance_query = relevance_query or query
    errors = []

    async def collect(search_query):
        tasks, labels = [], []
        if not skip_clawifi:
            clawifi_call = clawifi_fn or _clawifi
            tasks.append(asyncio.wait_for(
                _observed("Clawifi", clawifi_call(search_query)), timeout=14
            ))
            labels.append("Clawifi")
        if not skip_webrouter:
            tasks.append(_observed("WebRouter", _webrouter(search_query)))
            labels.append("WebRouter")
        tasks.append(_public_fallback(search_query))
        labels.append("public")
        outcomes = await asyncio.gather(*tasks, return_exceptions=True)
        combined, providers = [], []
        for label, outcome in zip(labels, outcomes):
            if isinstance(outcome, Exception):
                if label == "public":
                    errors.append("buscadores públicos: " + type(outcome).__name__)
                else:
                    errors.append(label + ": " + type(outcome).__name__)
                continue
            if label == "public":
                public_rows, public_provider = outcome
                rows = _filter_relevant(public_rows, relevance_query)
                if rows:
                    combined.extend(rows)
                    if public_provider and public_provider != "none":
                        providers.extend(public_provider.split("+"))
            else:
                rows = _filter_relevant(outcome, relevance_query)
                if rows:
                    combined.extend(rows)
                    providers.append(label)
                else:
                    errors.append(label + ": sin resultados pertinentes")
        return _norm(combined), list(dict.fromkeys(providers))

    rows, providers = await collect(query)
    # Expanded search strings can over-constrain smaller public indexes. If
    # they return nothing, retry once with the user's exact wording.
    if not rows and query.strip() != relevance_query.strip():
        rows, providers = await collect(relevance_query)
    if rows:
        return rows, "+".join(providers) or "none", errors
    return [], "none", errors

def _filter_tor_relevant(items, query):
    """Filtra ruido de Ahmia: una mención genérica de seguridad no basta."""
    normalized = unicodedata.normalize("NFKD", str(query or "").lower())
    normalized = "".join(c for c in normalized if not unicodedata.combining(c))
    query_terms = set(re.findall(r"[a-z0-9]{3,}", normalized))
    security_query = bool(query_terms & {
        "seguridad", "security", "informatica", "ciberseguridad",
        "cybersecurity", "infosec", "information",
    })
    domain_signals = {
        "security", "seguridad", "information", "informatica",
        "cybersecurity", "ciberseguridad", "infosec",
    }
    context_signals = {
        "computer", "computing", "network", "networks", "vulnerability",
        "vulnerabilities", "penetration", "pentest", "malware", "phishing",
        "encryption", "cryptography", "forensics", "cyber", "software",
        "redes", "sistemas",
    }
    strong_phrases = (
        "cybersecurity", "cyber security", "ciberseguridad", "infosec",
        "information security", "computer security", "network security",
        "seguridad informatica", "seguridad de la informacion",
        "penetration testing", "vulnerability research", "malware analysis",
        "digital forensics",
    )
    context_signals = context_signals | {
        "investigation", "resources", "tools", "defensive",
        "testing", "audit", "auditing", "incident", "response", "privacy",
        "exploit", "exploitation", "patch", "hardening", "osint",
    }
    kept = []
    for item in items or []:
        title = str(item.get("title") or "")
        description = str(item.get("snippet") or item.get("description") or "")
        text = unicodedata.normalize("NFKD", (title + " " + description).lower())
        text = "".join(c for c in text if not unicodedata.combining(c))
        tokens = set(re.findall(r"[a-z0-9]{3,}", text))
        domain_hits = sorted(tokens & domain_signals)
        context_hits = sorted(tokens & context_signals)
        phrase_hit = next((phrase for phrase in strong_phrases if phrase in text), None)
        # A category phrase alone is not enough: require at least one concrete
        # technical/research context signal to avoid accepting generic directories.
        if security_query:
            accepted = bool(phrase_hit and context_hits) or bool(domain_hits and context_hits)
            reason = (
                "security_context_match:" + ",".join(sorted(set(domain_hits + context_hits)))
                if accepted else
                "missing_infosec_context:" + ",".join(domain_hits + context_hits)
            )
        else:
            query_hits = sorted(token for token in query_terms if token in tokens)
            accepted = bool(query_hits)
            reason = ("query_topic_match:" + ",".join(query_hits)) if accepted else "no_query_topic_match"
        if accepted:
            kept.append(item)
        print(json.dumps({
            "event": "ahmia_relevance_filter",
            "url_host": (urlparse(str(item.get("url") or "")).hostname or "")[:120],
            "accepted": accepted, "reason": reason,
        }, ensure_ascii=False), flush=True)
    print(json.dumps({
        "event": "ahmia_relevance_summary", "query_exact": query,
        "received": len(items or []), "discarded": len(items or []) - len(kept),
        "accepted": len(kept),
    }, ensure_ascii=False), flush=True)
    return kept


async def buscar(query):
    query = " ".join(str(query or "").split())[:500]
    if not query:
        return {"status": "unavailable", "provider": "none", "results": [],
                "error": "La consulta de búsqueda está vacía."}

    tor_task = (
        asyncio.create_task(asyncio.wait_for(
            buscar_tor(query), timeout=TOR_SEARCH_BUDGET_SECONDS
        )) if tor_enabled() else None
    )

    relevance_query = query
    if (re.search(r"\b(mrna|arnm|vacun\w*)\b", query, re.I)
            and re.search(r"\b(adn|dna)\b", query, re.I)):
        relevance_query = query + " vacuna mRNA ARNm ADN núcleo citoplasma mecanismo"
        searches = [
            "vacunas ARNm ADN humano mecanismo núcleo citoplasma estudios primarios datos resultados negativos críticas metodológicas",
            "mRNA vaccines human DNA mechanism nucleus cytoplasm primary research independent replication methodological critiques",
            "vacunas ARNm ADN efectos adversos estudios independientes documentos críticos evidencia contraria",
        ]
    elif re.search(r"\b(adn|dna)\b", query, re.I):
        relevance_query = query + " ácido desoxirribonucleico DNA genética"
        searches = [
            "ADN ácido desoxirribonucleico definición estructura genética documentos científicos",
            "DNA deoxyribonucleic acid definition molecular structure genetics primary research",
            "ADN origen información genética evidencia científica hipótesis alternativas revisión crítica",
        ]
    elif re.search(r"\btierra\s+plana\b", query, re.I):
        relevance_query = (
            query + " forma shape esferoide esférica oblate spheroid geoide geoid geodesia"
        )
        searches = [
            "forma Tierra mediciones geodésicas esferoide oblato geoide datos gravimétricos",
            "Earth shape geodesy measurements oblate spheroid geoid gravity datasets independent research",
            "forma Tierra modelos alternativos mediciones independientes datos geodésicos análisis crítico",
        ]
    else:
        searches = [
            query + " sitio oficial documentación fuente primaria",
            query + " análisis independiente crítica experiencia usuarios",
            query + " archivos históricos datos originales hipótesis alternativa evidencia contraria",
        ]
    outcomes = await asyncio.gather(
        _buscar_una(searches[0], relevance_query),
        *(_buscar_una(q, relevance_query, skip_clawifi=True, skip_webrouter=True) for q in searches[1:]),
        return_exceptions=True,
    )
    combined, seen, providers, errors = [], set(), [], []
    for outcome in outcomes:
        if len(combined) >= 12:
            break
        if isinstance(outcome, Exception):
            errors.append("búsqueda: " + type(outcome).__name__)
            continue
        rows, provider, failures = outcome
        errors.extend(failures)
        if provider != "none":
            for provider_name in provider.split("+"):
                if provider_name and provider_name not in providers:
                    providers.append(provider_name)
        for row in rows:
            key = row["url"].rstrip("/").lower()
            if key in seen:
                continue
            seen.add(key)
            combined.append(row)
            if len(combined) >= 12:
                break

    if tor_task is not None:
        try:
            # Tor runs alongside conventional search; its 26-second budget starts
            # at query time, not after the public search providers have finished.
            tor_result = await tor_task
        except asyncio.TimeoutError:
            tor_result = {
                "status": "unavailable", "provider": "Tor/Ahmia",
                "results": [], "error": "search_budget_exceeded",
            }
        except Exception as exc:
            tor_result = {
                "status": "unavailable", "provider": "Tor/Ahmia",
                "results": [], "error": type(exc).__name__,
            }
    else:
        tor_result = {
            "status": "disabled", "provider": "Tor/Ahmia", "results": []
        }
    raw_tor_rows = tor_result.get("results", [])
    # Ahmia is an index, not a relevance oracle. Keep onion links only when
    # their indexed title/snippet matches the actual query variant used.
    tor_query = query
    indexed_onion_rows = [
        row for row in raw_tor_rows
        if (urlparse(str(row.get("url") or "")).hostname or "").lower().endswith(".onion")
    ]
    tor_rows = _filter_tor_relevant(indexed_onion_rows, tor_query)
    tor_indexed_url_count = len(indexed_onion_rows)
    tor_rejected_url_count = max(0, tor_indexed_url_count - len(tor_rows))
    if tor_result.get("status") == "ok" and indexed_onion_rows and not tor_rows:
        tor_result = {**tor_result, "status": "filtered", "error": "all_onion_results_filtered"}
    elif tor_result.get("status") in {"ok", "empty"} and not tor_rows:
        tor_result = {**tor_result, "status": "empty", "error": "no_onion_results"}
    for row in tor_rows:
        key = row["url"].rstrip("/").lower()
        if key not in seen:
            seen.add(key)
            combined.append(row)
    if tor_rows and tor_result.get("status") == "ok":
        providers.append("Ahmia/Tor")

    if combined:
        return {
            "status": "ok",
            "provider": "+".join(dict.fromkeys(providers)) or "none",
            "results": combined[:16],
            "tor_status": tor_result.get("status", "disabled"),
            "tor_error": tor_result.get("error"),
            "tor_query_used": tor_result.get("query_used") or tor_result.get("query_exact"),
            "socks_status": tor_result.get("socks_status", "disabled" if tor_result.get("status") == "disabled" else "unknown"),
            "tor_http_status": tor_result.get("http_status"),
            "query_attempts": int(tor_result.get("query_attempts", 0) or 0),
            "tor_query_error_count": int(tor_result.get("query_error_count", 0) or 0),
            "onion_url_count": len(tor_rows),
            "tor_indexed_url_count": tor_indexed_url_count,
            "tor_rejected_url_count": tor_rejected_url_count,
        }
    return {
        "status": "unavailable", "provider": "none", "results": [],
        "tor_status": tor_result.get("status", "disabled"),
        "tor_error": tor_result.get("error"),
        "tor_query_used": tor_result.get("query_used") or tor_result.get("query_exact"),
        "socks_status": tor_result.get("socks_status", "disabled" if tor_result.get("status") == "disabled" else "unknown"),
        "tor_http_status": tor_result.get("http_status"),
        "query_attempts": int(tor_result.get("query_attempts", 0) or 0),
        "tor_query_error_count": int(tor_result.get("query_error_count", 0) or 0),
        "onion_url_count": 0,
        "tor_indexed_url_count": tor_indexed_url_count,
        "tor_rejected_url_count": tor_rejected_url_count,
        "error": "No se obtuvieron resultados. " + "; ".join(errors[:6]),
    }
