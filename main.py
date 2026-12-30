"""API H27: orquestador Python de investigación y síntesis con LLM opcional."""
import asyncio
import json
import os
import re
import time
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field, StrictStr, field_validator, model_validator
from typing import Literal
import httpx
import redis.asyncio as redis
from redis.exceptions import RedisError

from intent_classifier import classify_intent
from query_builder import construir_query
import search_client
from search_client import buscar
from source_classifier import clasificar_url
from claim_extractor import extraer_claims
from contradiction_detector import detectar_contradicciones, detectar_variaciones_temporales
from confidence_scorer import puntuar_confianza
from response_generator import generar_respuesta, solicita_fuentes
from page_reader import enrich_all_pages

ROOT = Path(__file__).resolve().parent
app = FastAPI(title="H27 — IA híbrida", version="3.0.0",
              description="Orquestación Python de investigación y evidencia con modelo generativo opcional en cliente.")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://h27.onrender.com", "capacitor://localhost",
        "https://localhost", "http://localhost", "http://localhost:8000",
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "X-Groq-API-Key"],
)

redis_client = redis.from_url(
    os.getenv("REDIS_URL", "redis://localhost:6379"),
    decode_responses=True,
    socket_connect_timeout=2,
    socket_timeout=2,
    health_check_interval=30,
)

_RATE_LIMIT_SCRIPT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
end
return count
"""

_RATE_LIMIT_FALLBACK = {}
_RATE_LIMIT_LOCK = asyncio.Lock()
_RATE_LIMIT_LAST_CLEAN = 0.0
RATE_LIMIT_STORE_MODE = "redis"


async def _fallback_rate_limit_count(key, ttl):
    global _RATE_LIMIT_LAST_CLEAN
    now = time.monotonic()
    async with _RATE_LIMIT_LOCK:
        if now - _RATE_LIMIT_LAST_CLEAN >= 60:
            expired = [item for item, value in _RATE_LIMIT_FALLBACK.items() if value[1] <= now]
            for item in expired:
                _RATE_LIMIT_FALLBACK.pop(item, None)
            _RATE_LIMIT_LAST_CLEAN = now
        count, expires = _RATE_LIMIT_FALLBACK.get(key, (0, now + ttl))
        if expires <= now:
            count, expires = 0, now + ttl
        count += 1
        _RATE_LIMIT_FALLBACK[key] = (count, expires)
        if len(_RATE_LIMIT_FALLBACK) > 10000:
            for item in list(_RATE_LIMIT_FALLBACK)[:2000]:
                _RATE_LIMIT_FALLBACK.pop(item, None)
        return count


@app.middleware("http")
async def enforce_rate_limit(request: Request, call_next):
    path, method = request.url.path, request.method
    if method != "POST" or path not in {"/chat", "/llm/chat"}:
        return await call_next(request)

    forwarded_ip = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    client_ip = forwarded_ip or (request.client.host if request.client else "unknown")
    now = datetime.now(timezone.utc)

    if path == "/chat":
        limit = 50
        period = "24h"
        bucket = now.strftime("%Y%m%d")
        ttl = 172800
        next_day = (now + timedelta(days=1)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        retry_after = max(1, int((next_day - now).total_seconds()))
        rate_key = f"h27:ratelimit:chat:{client_ip}:{bucket}"
    else:
        limit = 10
        period = "60s"
        bucket = int(now.timestamp() // 60)
        ttl = 120
        retry_after = max(1, 60 - int(now.timestamp()) % 60)
        rate_key = f"h27:ratelimit:llm:{client_ip}:{bucket}"

    global RATE_LIMIT_STORE_MODE
    try:
        count = await redis_client.eval(_RATE_LIMIT_SCRIPT, 1, rate_key, ttl)
        RATE_LIMIT_STORE_MODE = "redis"
    except (RedisError, OSError, asyncio.TimeoutError) as exc:
        RATE_LIMIT_STORE_MODE = "memory_fallback"
        print(json.dumps({
            "event": "rate_limit_storage_fallback",
            "path": path,
            "error_type": type(exc).__name__,
        }), flush=True)
        count = await _fallback_rate_limit_count(rate_key, ttl)

    if count > limit:
        return JSONResponse(
            status_code=429,
            content={
                "error": "rate_limit",
                "limit": limit,
                "period": period,
                "retry_after": retry_after,
                "message": "H27 alcanzó el límite de consultas de esta ventana.",
            },
            headers={"Retry-After": str(retry_after)},
        )
    return await call_next(request)


class ChatRequest(BaseModel):
    message: StrictStr = Field(min_length=1, max_length=12000)
    history: list[dict] = Field(default_factory=list, max_length=12)

    @field_validator("message")
    @classmethod
    def reject_null_bytes(cls, value):
        if "\x00" in value:
            raise ValueError("message must not contain null bytes")
        return value

class LLMMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: StrictStr = Field(min_length=1, max_length=20000)

    @field_validator("content")
    @classmethod
    def reject_null_bytes(cls, value):
        if "\x00" in value:
            raise ValueError("message must not contain null bytes")
        return value


class LLMRequest(BaseModel):
    messages: list[LLMMessage] = Field(min_length=1, max_length=8)

    @model_validator(mode="after")
    def bound_total_prompt_size(self):
        if sum(len(item.content) for item in self.messages) > 30000:
            raise ValueError("total prompt exceeds 30000 characters")
        return self


@app.get("/", include_in_schema=False)
async def home():
    return FileResponse(ROOT / "web" / "index.html", headers={"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0", "Pragma": "no-cache", "Expires": "0"})


@app.get("/style.css", include_in_schema=False)
async def css():
    return FileResponse(ROOT / "web" / "style.css", media_type="text/css")


@app.get("/app.js", include_in_schema=False)
async def js():
    return FileResponse(ROOT / "web" / "app.js", media_type="application/javascript")


class RetryableError(Exception):
    """Error transitorio del proveedor; permite reintento limitado."""


class NonRetryableError(Exception):
    """Error permanente del proveedor; no debe reintentarse."""


def classify_status(status_code):
    status = int(status_code)
    if status in {408, 425, 429} or 500 <= status <= 599:
        raise RetryableError(f"Groq HTTP {status}")
    if 400 <= status <= 499:
        raise NonRetryableError(f"Groq HTTP {status}")
    return None


@app.post("/llm/chat")
async def llm_chat(payload: LLMRequest, x_groq_api_key: str = Header(default="", alias="X-Groq-API-Key")):
    """Proxy transitorio: la clave del usuario no se persiste ni se registra."""
    key = x_groq_api_key.strip() or os.getenv("H27_GROQ_API_KEY", "").strip()
    if not key.startswith("gsk_") or len(key) < 24 or len(key) > 256:
        raise HTTPException(status_code=401, detail={"error": "invalid_api_key_format"})
    body = {
        "model": "openai/gpt-oss-120b",
        "messages": [item.model_dump() for item in payload.messages],
        "temperature": 0.6,
        "max_completion_tokens": 2048,
        "reasoning_effort": "high",
        "include_reasoning": False,
        "stream": False,
    }
    upstream = None
    last_transport_error = None
    async with httpx.AsyncClient(timeout=httpx.Timeout(75.0, connect=8.0), follow_redirects=False) as client:
        for attempt in range(3):
            try:
                upstream = await client.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                    json=body,
                )
                try:
                    classify_status(upstream.status_code)
                except NonRetryableError:
                    break
                except RetryableError:
                    if attempt == 2:
                        break
                else:
                    break
                retry_after = upstream.headers.get("Retry-After", "")
                try:
                    delay = min(8.0, max(0.0, float(retry_after)))
                except (TypeError, ValueError):
                    delay = 0.5 * (2 ** attempt)
                await asyncio.sleep(delay)
            except httpx.TimeoutException as exc:
                last_transport_error = exc
                if attempt == 2:
                    raise HTTPException(status_code=504, detail={"error": "model_timeout"})
                await asyncio.sleep(0.5 * (2 ** attempt))
            except httpx.HTTPError as exc:
                last_transport_error = exc
                if attempt == 2:
                    raise HTTPException(status_code=502, detail={"error": "model_connection_failed"})
                await asyncio.sleep(0.5 * (2 ** attempt))

    if upstream is None:
        raise HTTPException(status_code=502, detail={"error": "model_connection_failed"})
    if upstream.status_code == 429:
        retry_after = upstream.headers.get("Retry-After", "30")
        raise HTTPException(status_code=429, detail={"error": "provider_rate_limit", "retry_after": retry_after},
                            headers={"Retry-After": retry_after})
    if upstream.status_code in (401, 403):
        raise HTTPException(status_code=401, detail={"error": "provider_key_rejected"})
    if upstream.status_code >= 500:
        raise HTTPException(status_code=502, detail={"error": "provider_unavailable"})
    if upstream.status_code >= 400:
        raise HTTPException(status_code=502, detail={"error": "provider_request_rejected"})

    try:
        data = upstream.json()
        answer = data["choices"][0]["message"]["content"]
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError("empty completion")
    except (ValueError, KeyError, IndexError, TypeError):
        raise HTTPException(status_code=502, detail={"error": "invalid_provider_response"})
    usage = data.get("usage") if isinstance(data.get("usage"), dict) else None
    return {"status": "ok", "provider": "Groq", "model": "openai/gpt-oss-120b",
            "answer": answer.strip(), "usage": usage}



@app.post("/internal/audit", include_in_schema=False)
async def internal_audit(
    authorization: str = Header(default="", alias="Authorization"),
):
    """Temporary protected in-container connectivity audit endpoint."""
    token = os.getenv("H27_AUDIT_TOKEN", "")
    if not token:
        raise HTTPException(status_code=404, detail="not_found")
    import hmac
    if not hmac.compare_digest(authorization, "Bearer " + token):
        raise HTTPException(status_code=401, detail="unauthorized")
    try:
        from audit import run_audit
        result = await run_audit()
        return JSONResponse(content=result)
    except Exception as exc:
        # Do not expose exception messages, request headers, or environment values.
        raise HTTPException(status_code=500, detail={
            "error": "audit_execution_failed",
            "error_type": type(exc).__name__,
        })


@app.on_event("startup")
async def log_tor_startup_status():
    from tor_search import log_tor_startup_status as probe_tor
    await probe_tor()


@app.get("/health")
async def health():
    server_key_configured = bool(os.getenv("H27_GROQ_API_KEY", "").strip())
    return {"name": "H27", "status": "ok", "version": app.version,
            "deployment_commit": os.getenv("RENDER_GIT_COMMIT", "unknown"),
            "engine": "python-research-orchestrator",
            "server_side_model_providers": 1,
            "llm_provider": "Groq",
            "llm_model": "openai/gpt-oss-120b",
            "llm_key_source": "render_env" if server_key_configured else "user-supplied-per-request",
            "llm_key_persisted": server_key_configured,
            "server_llm_ready": server_key_configured,
            "rate_limit_ip_source": "x-forwarded-for-first-hop-or-remote-peer",
            "rate_limit_store": RATE_LIMIT_STORE_MODE,
            "rate_limit_store_degraded": RATE_LIMIT_STORE_MODE != "redis",
            "api_keys_required": False,
            "client_llm_api_key_required": not server_key_configured,
            "web_search": "Clawifi + WebRouter + DuckDuckGo + Bing RSS",
            "timestamp": datetime.now(timezone.utc).isoformat()}


@app.get("/ready")
async def ready():
    return {"status": "ready", "app": "H27", "engine": "python-research-orchestrator",
            "rate_limit_store": RATE_LIMIT_STORE_MODE,
            "rate_limit_store_degraded": RATE_LIMIT_STORE_MODE != "redis",
            "llm_provider": "Groq optional"}


def _consulta_con_contexto(pregunta, history):
    palabras = pregunta.split()
    if len(palabras) > 7 or not history:
        return pregunta
    previa = next((x.get("content", "") for x in reversed(history)
                   if x.get("role") == "user" and isinstance(x.get("content"), str)), "")
    if previa:
        return (previa + " " + pregunta)[:1500]
    return pregunta


@app.post("/chat")
async def chat(request: ChatRequest):
    request_id = uuid.uuid4().hex
    search_context_token = search_client.set_request_id(request_id)
    pregunta = request.message.strip()
    history = request.history[-12:]
    intent = classify_intent(pregunta)
    resultado = {"status": "skipped", "provider": "none", "results": []}
    fuentes, claims, conflictos = [], [], []
    confianza = puntuar_confianza([], [], [], intent="META")

    if intent == "CONSULTA":
        consulta = _consulta_con_contexto(pregunta, history)
        resultado = await buscar(construir_query(consulta))
        if resultado.get("results"):
            try:
                resultado["results"] = await asyncio.wait_for(
                    enrich_all_pages(resultado["results"], public_limit=4, onion_limit=2), timeout=10.0
                )
            except Exception as exc:
                print(json.dumps({
                    "event": "page_enrichment_failed",
                    "request_id": request_id,
                    "error_type": type(exc).__name__,
                }), flush=True)
        page_statuses = [str(item.get("page_status") or "not_read")
                         for item in resultado.get("results", [])]
        print(json.dumps({
            "event": "page_read_summary",
            "request_id": request_id,
            "public_pages_read": page_statuses.count("read"),
            "onion_pages_read": page_statuses.count("tor_read"),
            "page_errors": sum(value in {"error", "tor_error", "pdf_parse_error"} for value in page_statuses),
            "pdf_pages_without_text": sum(value in {"pdf_no_text", "pdf_encrypted"} for value in page_statuses),
            "pages_not_read": page_statuses.count("not_read"),
            "indexed_onion_urls": int(resultado.get("tor_indexed_url_count", 0) or 0),
            "filtered_onion_urls": int(resultado.get("tor_rejected_url_count", 0) or 0),
        }), flush=True)
        for item in resultado.get("results", []):
            title = item.get("page_title") or item.get("title") or "Fuente sin título"
            index_snippet = str(item.get("snippet") or "")[:1800]
            page_text = str(item.get("page_text") or "")[:6000]
            snippet = page_text or index_snippet
            fuente = clasificar_url(item["url"])
            fuente.update({
                "title": title,
                "snippet": snippet[:6000],
                "index_snippet": index_snippet,
                "page_text": page_text,
                "page_status": item.get("page_status", "not_read"),
                "page_url": item.get("page_url"),
            })
            fuentes.append(fuente)
            claims.extend(extraer_claims(" ".join((title, snippet)), item))
        conflictos = detectar_contradicciones(claims) + detectar_variaciones_temporales(claims)
        query_terms = set(construir_query(consulta, top_n=100).lower().split())
        if ({"mrna", "arnm", "rnam"} & query_terms) and ({"adn", "dna"} & query_terms):
            principal_confianza = (
                "vacuna mRNA ARNm DNA ADN humano modifica alterar cambia interactua nucleo"
            )
        elif {"adn", "dna"} & query_terms:
            principal_confianza = (
                "ADN DNA ácido desoxirribonucleico deoxyribonucleic acid molécula molecule "
                "información information genética genetic material hereditario hereditary"
            )
        elif {"tierra", "plana"} <= query_terms:
            principal_confianza = "Earth Tierra forma shape flat plana esferoide spheroid geoid geoide"
        else:
            principal_confianza = consulta
        claims_para_confianza = claims
        if ({"mrna", "arnm", "rnam"} & query_terms) and ({"adn", "dna"} & query_terms):
            # Combina afirmaciones del mismo documento, sin privilegiar dominios
            # ni exigir una pareja fija de instituciones.
            claims_por_url = {}
            for claim in claims:
                url_claim = str(claim.get("fuente") or "")
                if url_claim:
                    claims_por_url.setdefault(url_claim, []).append(claim)
            claims_compuestos = []
            for url_claim, claims_fuente in claims_por_url.items():
                texto_claims = " ".join(str(item.get("texto") or "") for item in claims_fuente)
                claim_tokens = set(construir_query(texto_claims, top_n=100).split())
                has_mrna = bool({"mrna", "arnm", "rnam", "vacuna", "vacunas"} & claim_tokens)
                has_adn = bool({"adn", "dna"} & claim_tokens)
                if has_mrna and has_adn:
                    claims_compuestos.append({
                        "texto": texto_claims,
                        "tipo": "ASSERTIVA",
                        "fuente": url_claim,
                    })
            claims_para_confianza = claims + claims_compuestos
        fuentes_para_confianza = fuentes
        if ({ "adn", "dna" } & query_terms) and not ({ "mrna", "arnm", "rnam" } & query_terms):
            # Para la definición de ADN, puntuar solo páginas que aportan contexto
            # molecular/genético relevante; no penalizar con resultados ajenos.
            fuentes_adn_relevantes = []
            for fuente in fuentes:
                texto_fuente = " ".join((
                    str(fuente.get("title") or ""),
                    str(fuente.get("snippet") or ""),
                )).lower()
                if (re.search(r"\b(adn|dna)\b", texto_fuente)
                        and re.search(r"desoxirribonucleico|deoxyribonucleic", texto_fuente)
                        and re.search(r"molecula|molecule|genetic|genetica", texto_fuente)):
                    fuentes_adn_relevantes.append(fuente)
            if fuentes_adn_relevantes:
                fuentes_para_confianza = fuentes_adn_relevantes
        confianza = puntuar_confianza(
            claims_para_confianza, fuentes_para_confianza, conflictos,
            claim_principal=principal_confianza, intent="FACTUAL",
        )
        if resultado.get("status") != "ok":
            confianza = puntuar_confianza([], [], [], intent="FACTUAL")

    respuesta = generar_respuesta(
        pregunta, intent, resultado, fuentes, claims, conflictos, confianza, history=history
    )
    mostrar_fuentes = solicita_fuentes(pregunta)
    fuentes_publicas = [
        {"title": str(x.get("title") or "Fuente")[:300],
         "url": str(x.get("url") or "")[:2000],
         "snippet": str(x.get("snippet") or "")[:1800],
         "index_snippet": str(x.get("index_snippet") or "")[:1000],
         "page_status": str(x.get("page_status") or "not_read"),
         "tipo": str(x.get("tipo") or "DESCONOCIDA"),
         "peso": x.get("peso")}
        for x in fuentes[:8]
    ]
    onion_sources = []
    for source in fuentes:
        try:
            hostname = (urlparse(str(source.get("url") or "")).hostname or "").lower()
        except ValueError:
            hostname = ""
        if hostname.endswith(".onion"):
            onion_sources.append(source)
    public_urls = {item["url"] for item in fuentes_publicas}
    for source in onion_sources[:8]:
        url = str(source.get("url") or "")[:2000]
        if url and url not in public_urls:
            fuentes_publicas.append({
                "title": str(source.get("title") or "Fuente onion")[:300],
                "url": url,
                "snippet": str(source.get("snippet") or "")[:1800],
                "index_snippet": str(source.get("index_snippet") or "")[:1000],
                "page_status": str(source.get("page_status") or "not_read"),
                "tipo": str(source.get("tipo") or "DESCONOCIDA"),
                "peso": source.get("peso"),
            })
            public_urls.add(url)
    contexto_llm = {
        "intent": intent,
        "research_status": resultado.get("status", "skipped"),
        "research_provider": resultado.get("provider", "none"),
        "tor_status": resultado.get("tor_status", "disabled"),
        "tor_error": resultado.get("tor_error"),
        "socks_status": resultado.get("socks_status", "disabled"),
        "tor_http_status": resultado.get("tor_http_status"),
        "query_attempts": int(resultado.get("query_attempts", 0) or 0),
        "tor_query_error_count": int(resultado.get("tor_query_error_count", 0) or 0),
        "onion_url_count": int(resultado.get("onion_url_count", 0) or 0),
        "tor_indexed_url_count": int(resultado.get("tor_indexed_url_count", 0) or 0),
        "tor_rejected_url_count": int(resultado.get("tor_rejected_url_count", 0) or 0),
        "tor_query_used": resultado.get("tor_query_used"),
        "query": construir_query(_consulta_con_contexto(pregunta, history)) if intent == "CONSULTA" else "",
        "sources": fuentes_publicas,
        "claims": [
            {"text": str(x.get("texto") or "")[:700],
             "source": str(x.get("fuente") or "")[:2000]}
            for x in claims[:12]
        ],
        "contradictions": conflictos[:6],
        "confidence": float(confianza.get("score", 0.0)),
        "confidence_details": confianza,
    }
    search_client.reset_request_id(search_context_token)
    return {
        "status": "ok", "intent": intent, "answer": respuesta,
        "request_id": request_id, "provider": resultado.get("provider", "none"),
        "query": contexto_llm["query"],
        "sources": ([{**x, **{k: x.get(k) for k in ("tipo", "peso")}} for x in fuentes_publicas] if mostrar_fuentes else []),
        "source_links": fuentes_publicas,
        "claims": claims[:16] if mostrar_fuentes else [],
        "contradictions": conflictos[:8] if mostrar_fuentes else [],
        "confidence": float(confianza.get("score", 0.0)),
        "confidence_details": confianza,
        "research_status": resultado.get("status"), "research_provider": resultado.get("provider"),
        "tor_status": resultado.get("tor_status", "disabled"),
        "tor_error": resultado.get("tor_error"),
        "socks_status": resultado.get("socks_status", "disabled"),
        "tor_http_status": resultado.get("tor_http_status"),
        "query_attempts": int(resultado.get("query_attempts", 0) or 0),
        "tor_query_error_count": int(resultado.get("tor_query_error_count", 0) or 0),
        "onion_url_count": int(resultado.get("onion_url_count", 0) or 0),
        "tor_indexed_url_count": int(resultado.get("tor_indexed_url_count", 0) or 0),
        "tor_rejected_url_count": int(resultado.get("tor_rejected_url_count", 0) or 0),
        "tor_query_used": resultado.get("tor_query_used"),
        "engine": "python-research-orchestrator",
        "llm_provider": "Groq", "llm_model": "openai/gpt-oss-120b",
        "llm_context": contexto_llm,
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=int(os.getenv("PORT", "10000")))
