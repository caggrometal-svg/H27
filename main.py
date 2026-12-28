"""API H27: motor determinista de análisis escéptico, sin proveedores externos."""
import asyncio
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field, StrictStr, field_validator

from intent_classifier import classify_intent
from query_builder import construir_query
from search_client import buscar
from source_classifier import clasificar_url
from claim_extractor import extraer_claims
from contradiction_detector import detectar_contradicciones
from confidence_scorer import puntuar_confianza
from response_generator import generar_respuesta

ROOT = Path(__file__).resolve().parent
app = FastAPI(title="H27 — Motor escéptico propio", version="2.0.0",
              description="Motor heurístico Python auditable; sin inferencia externa.")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://h27.onrender.com", "capacitor://localhost",
        "http://localhost", "http://localhost:8000",
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)

# Rate limiting por proceso/instancia. Render Free con una instancia en la config actual.
_REQUESTS_BY_IP = {}
_RATE_LIMIT_LOCK = asyncio.Lock()
_LAST_CLEANUP = time.monotonic()


@app.middleware("http")
async def enforce_rate_limit(request: Request, call_next):
    global _LAST_CLEANUP
    path, method = request.url.path, request.method
    limit = 20 if path == "/chat" and method == "POST" else 60 if method == "GET" and path not in {"/health", "/ready"} else None
    if limit is not None:
        now = time.monotonic()
        forwarded_ip = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        client_ip = forwarded_ip or (request.client.host if request.client else "unknown")
        rate_key = (client_ip, "chat" if path == "/chat" and method == "POST" else "get")
        async with _RATE_LIMIT_LOCK:
            if now - _LAST_CLEANUP >= 60:
                for key, values in list(_REQUESTS_BY_IP.items()):
                    recent = [stamp for stamp in values if now - stamp <= 120]
                    if recent:
                        _REQUESTS_BY_IP[key] = recent
                    else:
                        _REQUESTS_BY_IP.pop(key, None)
                _LAST_CLEANUP = now
            recent = [stamp for stamp in _REQUESTS_BY_IP.get(rate_key, [])
                      if now - stamp < 60]
            if len(recent) >= limit:
                retry_after = max(1, int(60 - (now - recent[0]) + 0.999))
                return JSONResponse(
                    status_code=429,
                    content={
                        "error": "rate_limit",
                        "retry_after": retry_after,
                        "message": f"H27 necesita pausa. Intenta en {retry_after} segundos.",
                    },
                    headers={"Retry-After": str(retry_after)},
                )
            recent.append(now)
            _REQUESTS_BY_IP[rate_key] = recent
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


@app.get("/", include_in_schema=False)
async def home():
    return FileResponse(\n        ROOT / "web" / "index.html",\n        headers={\n            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",\n            "Pragma": "no-cache",\n            "Expires": "0",\n        },\n    )


@app.get("/style.css", include_in_schema=False)
async def css():
    return FileResponse(ROOT / "web" / "style.css", media_type="text/css")


@app.get("/app.js", include_in_schema=False)
async def js():
    return FileResponse(ROOT / "web" / "app.js", media_type="application/javascript")


@app.get("/health")
async def health():
    return {"name": "H27", "status": "ok", "version": app.version,
            "deployment_commit": os.getenv("RENDER_GIT_COMMIT", "unknown"),
            "engine": "heuristic-python", "external_model_providers": 0, "rate_limit_ip_source": "x-forwarded-for-first-hop-or-remote-peer",
            "api_keys_required": False, "web_search": "Clawifi MCP with WebRouter fallback",
            "timestamp": datetime.now(timezone.utc).isoformat()}


@app.get("/ready")
async def ready():
    return {"status": "ready", "app": "H27", "engine": "heuristic-python"}


@app.post("/chat")
async def chat(request: ChatRequest):
    pregunta = request.message.strip()
    intent = classify_intent(pregunta)
    if intent in {"SALUDO", "META"}:
        resultado = {"status": "skipped", "provider": "none", "results": []}
        fuentes, claims, conflictos = [], [], []
        confianza = puntuar_confianza([], [], [])
    else:
        query = construir_query(pregunta)
        resultado = await buscar(query)
        fuentes = []
        claims = []
        for item in resultado.get("results", []):
            fuente = clasificar_url(item["url"])
            fuente.update({"title": item.get("title", ""), "snippet": item.get("snippet", "")})
            fuentes.append(fuente)
            claims.extend(extraer_claims(item.get("snippet", ""), item))
        conflictos = detectar_contradicciones(claims)
        confianza = puntuar_confianza(claims, fuentes, conflictos, claim_principal=pregunta)
        if resultado.get("status") != "ok":
            confianza = puntuar_confianza([], [], [])
    respuesta = generar_respuesta(pregunta, intent, resultado, fuentes, claims, conflictos, confianza)
    mapa = {x["url"]: x for x in fuentes}
    sources = [{**x, **mapa.get(x["url"], {"tipo": "DESCONOCIDA", "peso": .3})}
               for x in resultado.get("results", [])]
    return {"status": "ok", "intent": intent, "answer": respuesta,
            "query": construir_query(pregunta) if intent == "CONSULTA" else "",
            "sources": sources, "claims": claims[:16], "contradictions": conflictos[:8],
            "confidence": confianza, "research_status": resultado.get("status"),
            "research_provider": resultado.get("provider"), "engine": "heuristic-python",
            "external_models_configured": False}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=int(os.getenv("PORT", "10000")))
