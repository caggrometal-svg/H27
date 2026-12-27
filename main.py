"""API H27: motor determinista de análisis escéptico, sin proveedores externos."""
import os
from datetime import datetime, timezone
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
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
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=False,
                   allow_methods=["GET", "POST", "OPTIONS"], allow_headers=["Content-Type"])


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=12000)
    history: list[dict] = Field(default_factory=list, max_length=12)


@app.get("/", include_in_schema=False)
async def home():
    return FileResponse(ROOT / "web" / "index.html")


@app.get("/style.css", include_in_schema=False)
async def css():
    return FileResponse(ROOT / "web" / "style.css", media_type="text/css")


@app.get("/app.js", include_in_schema=False)
async def js():
    return FileResponse(ROOT / "web" / "app.js", media_type="application/javascript")


@app.get("/health")
async def health():
    return {"name": "H27", "status": "ok", "version": app.version,
            "engine": "heuristic-python", "llm_providers": 0,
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
            "llm_configured": False}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=int(os.getenv("PORT", "10000")))
