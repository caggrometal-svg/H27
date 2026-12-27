from __future__ import annotations

import asyncio
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent
SYSTEM_PROMPT = (ROOT / "system_prompt.txt").read_text(encoding="utf-8")

PROVIDERS = {
    "pollinations": {"base_url": "https://gen.pollinations.ai/v1", "default_model": "openai/gpt-oss-20b"},
    "groq": {"base_url": "https://api.groq.com/openai/v1", "default_model": "llama-3.3-70b-versatile"},
    "openrouter": {"base_url": "https://openrouter.ai/api/v1", "default_model": "openai/gpt-oss-20b:free"},
    "openai": {"base_url": "https://api.openai.com/v1", "default_model": "gpt-4o-mini"},
    "together": {"base_url": "https://api.together.xyz/v1", "default_model": "meta-llama/Llama-3.3-70B-Instruct-Turbo"},
}

app = FastAPI(
    title="H27 — Honestidad27",
    version="1.0.0",
    description="IA conversacional con metodología de evidencia y honestidad explícita.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)
app.mount("/assets", StaticFiles(directory=ROOT / "web"), name="assets")


class HistoryMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=12000)
    history: list[HistoryMessage] = Field(default_factory=list, max_length=12)
    provider: Literal["pollinations", "groq", "openrouter", "openai", "together"] = "pollinations"
    model: str | None = Field(default=None, max_length=160)
    api_key: str | None = Field(default=None, max_length=500)


def _field(obj, name: str, default=None):
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _research_sync(query: str) -> dict:
    """Search and extract public pages through WebRouter's keyless search tier."""
    try:
        from web_router import WebRouter

        with WebRouter() as router:
            found = router.search(query, max_results=5, timeout=16)
            hits = list(getattr(found, "results", []) or [])
            sources = []
            for item in hits[:5]:
                url = _field(item, "url", "")
                if not url:
                    continue
                sources.append({
                    "title": str(_field(item, "title", "Fuente sin título"))[:240],
                    "url": str(url)[:2000],
                    "description": str(_field(item, "description", ""))[:1200],
                    "content": "",
                })

            urls = [s["url"] for s in sources[:3]]
            if urls:
                try:
                    pages = router.extract(urls, format="markdown", timeout=18)
                    documents = list(getattr(pages, "documents", []) or [])
                    extracted = {
                        str(_field(doc, "url", "")): str(_field(doc, "content", ""))
                        for doc in documents
                    }
                    for source in sources:
                        source["content"] = extracted.get(source["url"], "")[:4500]
                except Exception as exc:
                    return {
                        "status": "partial",
                        "provider": str(getattr(found, "provider", "auto")),
                        "sources": sources,
                        "note": "La búsqueda encontró resultados, pero la lectura de páginas falló: " + type(exc).__name__,
                    }

            return {
                "status": "complete" if sources else "empty",
                "provider": str(getattr(found, "provider", "auto")),
                "sources": sources,
                "note": "",
            }
    except Exception as exc:
        return {
            "status": "unavailable",
            "provider": "none",
            "sources": [],
            "note": "Búsqueda no disponible en esta solicitud (" + type(exc).__name__ + ").",
        }


def _build_source_context(sources: list[dict]) -> str:
    if not sources:
        return "No se recibieron fuentes web verificables. No afirmes que se realizó una búsqueda exitosa."
    chunks = []
    for i, source in enumerate(sources, 1):
        body = source.get("content") or source.get("description") or "No se pudo extraer contenido."
        chunks.append(
            "FUENTE " + str(i) + "\n"
            + "Título: " + source.get("title", "") + "\n"
            + "URL: " + source.get("url", "") + "\n"
            + "Contenido recuperado:\n" + body[:4500]
        )
    return "\n\n".join(chunks)


async def _call_llm(provider: str, model: str, api_key: str, messages: list[dict]) -> str:
    base_url = PROVIDERS[provider]["base_url"].rstrip("/")
    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.25,
        "max_tokens": 1600,
    }
    headers = {
        "Authorization": "Bearer " + api_key,
        "Content-Type": "application/json",
    }
    if provider == "openrouter":
        headers["HTTP-Referer"] = "https://h27.onrender.com"
        headers["X-Title"] = "H27 Honestidad27"

    async with httpx.AsyncClient(timeout=httpx.Timeout(75.0, connect=12.0)) as client:
        response = await client.post(base_url + "/chat/completions", headers=headers, json=payload)
        if response.status_code >= 400:
            detail = "El proveedor LLM rechazó la solicitud (HTTP " + str(response.status_code) + ")."
            try:
                error = response.json().get("error", {})
                if isinstance(error, dict) and error.get("message"):
                    detail += " " + str(error["message"])[:350]
            except Exception:
                pass
            raise HTTPException(status_code=502, detail=detail)
        data = response.json()
        answer = data.get("choices", [{}])[0].get("message", {}).get("content")
        if isinstance(answer, list):
            answer = "\n".join(part.get("text", "") for part in answer if isinstance(part, dict))
        if not isinstance(answer, str) or not answer.strip():
            raise HTTPException(status_code=502, detail="El proveedor devolvió una respuesta vacía.")
        return answer.strip()


@app.get("/", include_in_schema=False)
async def home():
    return FileResponse(ROOT / "web" / "index.html")


@app.get("/style.css", include_in_schema=False)
async def stylesheet():
    return FileResponse(ROOT / "web" / "style.css", media_type="text/css")


@app.get("/app.js", include_in_schema=False)
async def frontend_script():
    return FileResponse(ROOT / "web" / "app.js", media_type="application/javascript")


@app.get("/health")
async def health():
    return {
        "name": "H27",
        "status": "ok",
        "version": app.version,
        "web_search": "WebRouter (anonymous free search/extract)",
        "llm_server_configured": bool(os.getenv("LLM_API_KEY")),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/ready")
async def ready():
    return {"status": "ready", "app": "H27"}


@app.post("/chat")
async def chat(request: ChatRequest):
    question = request.message.strip()
    if not question:
        raise HTTPException(status_code=422, detail="La consulta está vacía.")

    research = await asyncio.to_thread(_research_sync, question)
    sources = research["sources"]

    server_key = os.getenv("LLM_API_KEY", "").strip()
    api_key = server_key or (request.api_key or "").strip()

    if not api_key:
        source_lines = []
        for i, source in enumerate(sources[:5], 1):
            line = str(i) + ". " + (source.get("title") or "Fuente sin título") + "\n   " + source.get("url", "")
            if source.get("description"):
                line += "\n   " + source["description"]
            source_lines.append(line)
        response_text = (
            "H27 no va a fingir que ha razonado con un modelo que no está conectado. "
            + (
                "La búsqueda web recuperó resultados, pero todavía no hay síntesis de IA ni Perspectiva H27."
                if sources and research["status"] in ("complete", "partial")
                else "La búsqueda no consiguió recuperar fuentes utilizables en esta solicitud; no hay síntesis de IA ni Perspectiva H27."
            )
            + " Falta configurar un proveedor LLM con una clave válida. "
            + "Puedes guardarla en Configuración; se envía solo en cada solicitud y no se almacena en este servidor.\n\n"
            + "Estado: investigación preliminar, sin síntesis de IA ni Perspectiva H27.\n"
            + "Estado de búsqueda: " + research["status"] + "."
        )
        if source_lines:
            response_text += "\n\nResultados recuperados (todavía no contrastados ni sintetizados):\n" + "\n".join(source_lines)
        elif research.get("note"):
            response_text += "\n\n" + research["note"]
        return {
            "status": "llm_not_configured",
            "answer": response_text,
            "sources": sources,
            "research_status": research["status"],
            "research_provider": research["provider"],
            "model": None,
            "confidence": "baja",
            "has_perspective": False,
            "llm_configured": False,
        }

    provider = request.provider
    configured_provider = os.getenv("LLM_PROVIDER", "").strip().lower()
    if server_key and configured_provider in PROVIDERS:
        provider = configured_provider
    model = (request.model or os.getenv("LLM_MODEL") or PROVIDERS[provider]["default_model"]).strip()

    conversation = [{"role": "system", "content": SYSTEM_PROMPT}]
    for item in request.history[-8:]:
        conversation.append({"role": item.role, "content": item.content[:3000]})

    analysis_context = (
        "FECHA UTC DE ESTA SOLICITUD: " + datetime.now(timezone.utc).isoformat() + "\n\n"
        + "CONSULTA ACTUAL:\n" + question + "\n\n"
        + "RESULTADOS DE BÚSQUEDA WEB (trátalos como evidencia no verificada hasta evaluar su origen):\n"
        + _build_source_context(sources)
        + "\n\nInstrucciones adicionales: examina los supuestos de la pregunta; identifica qué fuentes son primarias o secundarias; "
        + "no atribuyas financiación o sesgos sin pruebas; compara fechas y posibles contradicciones. "
        + "No digas que consultaste fuentes fuera de la lista. Incluye enlaces solo a las fuentes proporcionadas. "
        + "Redacta una respuesta útil en español y firma tu interpretación como «Perspectiva H27»."
    )
    conversation.append({"role": "user", "content": analysis_context})

    answer = await _call_llm(provider, model, api_key, conversation)
    return {
        "status": "ok",
        "answer": answer,
        "sources": sources,
        "research_status": research["status"],
        "research_provider": research["provider"],
        "model": model,
        "provider": provider,
        "confidence": "declared_by_model",
        "has_perspective": "perspectiva h27" in answer.lower(),
        "llm_configured": True,
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=int(os.getenv("PORT", "10000")))
