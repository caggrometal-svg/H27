"""Búsqueda dual: documentos oficiales y contraste independiente/comunitario."""
import asyncio
import httpx

URL = "https://api.clawifi.dev/mcp"

def _items(x):
    if isinstance(x, dict):
        if isinstance(x.get("results"), list):
            return x["results"]
        for k in ("result", "data", "items"):
            if k in x:
                z = _items(x[k])
                if z:
                    return z
        for c in x.get("content", []):
            if isinstance(c, dict) and c.get("text"):
                import json
                try:
                    z = _items(json.loads(c["text"]))
                    if z:
                        return z
                except Exception:
                    pass
    if isinstance(x, list):
        return x
    return []

def _norm(items):
    out = []
    for x in items:
        if not isinstance(x, dict):
            continue
        u = x.get("url") or x.get("link")
        if not isinstance(u, str) or not u.startswith(("https://", "http://")):
            continue
        out.append({"title": str(x.get("title") or "Fuente sin título")[:240],
                    "url": u[:2000],
                    "snippet": str(x.get("snippet") or x.get("description") or x.get("content") or "")[:1800]})
        if len(out) >= 8:
            break
    return out

def _parse_mcp_response(response):
    try:
        return response.json()
    except ValueError:
        for line in response.text.splitlines():
            if line.startswith("data:"):
                import json
                try:
                    return json.loads(line[5:].strip())
                except ValueError:
                    continue
        raise RuntimeError("MCP devolvió una respuesta no interpretable")

async def _clawifi(q):
    async with httpx.AsyncClient(timeout=15, follow_redirects=True) as c:
        r = await c.post(URL, json={"jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                       "clientInfo": {"name": "H27", "version": "2.1"}}})
        r.raise_for_status()
        h = {"Accept": "application/json, text/event-stream"}
        if r.headers.get("mcp-session-id"):
            h["mcp-session-id"] = r.headers["mcp-session-id"]
        await c.post(URL, headers=h, json={"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
        r = await c.post(URL, headers=h, json={"jsonrpc": "2.0", "id": 2, "method": "tools/call",
            "params": {"name": "search_free", "arguments": {"query": q}}})
        r.raise_for_status()
        j = _parse_mcp_response(r)
        if j.get("error"):
            raise RuntimeError("Clawifi tool error")
        return _norm(_items(j.get("result", j)))

async def _fallback(q):
    def run():
        from web_router import WebRouter
        with WebRouter() as w:
            r = w.search(q, max_results=8, timeout=15)
            return _norm([{"title": getattr(x, "title", ""), "url": getattr(x, "url", ""),
                           "snippet": getattr(x, "description", "")}
                          for x in (getattr(r, "results", []) or [])])
    return await asyncio.to_thread(run)

async def _buscar_una(q):
    try:
        a = await asyncio.wait_for(_clawifi(q), timeout=15)
        if a:
            return a, "Clawifi"
    except Exception:
        pass
    try:
        b = await asyncio.wait_for(_fallback(q), timeout=15)
        if b:
            return b, "WebRouter"
    except Exception:
        pass
    return [], "none"

async def buscar(q):
    consultas = [
        q + " sitio oficial documentación primaria",
        q + " análisis independiente crítica comunidad foro experiencia usuarios",
    ]
    resultados = await asyncio.gather(*(_buscar_una(x) for x in consultas))
    combinados, vistos, proveedores = [], set(), []
    for items, proveedor in resultados:
        if proveedor not in proveedores and proveedor != "none":
            proveedores.append(proveedor)
        for item in items:
            url = item["url"].rstrip("/")
            if url in vistos:
                continue
            vistos.add(url)
            combinados.append(item)
            if len(combinados) >= 12:
                break
    if combinados:
        return {"status": "ok", "provider": "+".join(proveedores), "results": combinados[:12]}
    return {"status": "unavailable", "provider": "none", "results": [],
            "error": "No se obtuvieron resultados de ninguna de las dos búsquedas"}
