from __future__ import annotations

import asyncio
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from openai import AsyncOpenAI
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent
SYSTEM_PROMPT = (ROOT / "system_prompt.txt").read_text(encoding="utf-8")

PROVIDERS = {
    "groq": {
        "base_url": "https://api.groq.com/openai/v1",
        "default_model": "llama-3.3-70b-versatile",
        "label": "Groq",
    },
    "openrouter": {
        "base_url": "https://openrouter.ai/api/v1",
        "default_model": "meta-llama/llama-3.3-70b-instruct:free",
        "label": "OpenRouter",
    },
    "gemini": {
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "default_model": "gemini-2.0-flash",
        "label": "Google Gemini",
    },
}

app = FastAPI(
    title="H27 — Honestidad27",
    version="1.1.0",
    description="IA conversacional escéptica, con investigación web y síntesis explícita.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)


class HistoryMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=12000)
    history: list[HistoryMessage] = Field(default_factory=list, max_length=12)
    provider: Literal["groq", "openrouter", "gemini"] = "groq"
    model: str | None = Field(default=None, max_length=160)
    api_key: str | None = Field(default=None, max_length=500)


class TestRequest(BaseModel):
    provider: Literal["groq", "openrouter", "gemini"] = "groq"
    model: str | None = Field(default=None, max_length=160)
    api_key: str = Field(min_length=8, max_length=500)


def _field(obj, name: str, default=None):
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _is_small_talk(query: str) -> bool:
    text = re.sub(r"[¿?¡!]", " ", query.lower())
    text = re.sub(r"[^\\wáéíóúüñ ]", " ", text, flags=re.UNICODE)
    text = re.sub(r"\\s+", " ", text).strip()
    patterns = [
        r"^(hola|holi|buenas|buen día|buenos días|buenas tardes|buenas noches|hey|hi|hello|qué tal|como estas|cómo estás)$",
        r"^(gracias|muchas gracias|vale|ok|okay|listo|entiendo|perfecto|adios|adiós|hasta luego)$",
        r"^(quien eres|quién eres|que eres|qué eres|como te llamas|cómo te llamas|que puedes hacer|qué puedes hacer|cual es tu propósito|cuál es tu propósito)$",
        r"^(cuentame un chiste|cuéntame un chiste|dime un chiste|sorprendeme|sorpréndeme)$",
    ]
    words = text.split()
    first_word = words[0] if words else ""
    short_greetings = {"hola", "holaa", "holaaa", "buenas", "hey", "hi", "hello", "holi"}
    return (
        any(re.fullmatch(pattern, text) for pattern in patterns)
        or (len(words) <= 4 and first_word in short_greetings)
        or (len(words) <= 2 and text in {"gracias", "ok", "vale"})
    )

def _requires_research(query: str) -> bool:
    if _is_small_talk(query):
        return False
    lowered = query.lower()
    current_markers = (
        "hoy", "ahora", "actual", "último", "ultima", "última", "reciente", "2026", "2025",
        "esta semana", "este mes", "ayer", "noticia", "noticias", "precio", "cotización",
        "presidente", "elección", "elecciones", "guerra", "ley vigente", "últimas cifras",
    )
    factual_markers = (
        "es cierto", "es verdad", "verdadero", "falso", "demuestra", "evidencia", "estudio",
        "investigación", "datos", "fuente", "fuentes", "según", "afirma", "afirmó", "científica",
        "científico", "ciencia oficial", "teoría", "conspiración", "historia", "fecha real",
        "quién", "quien", "cuándo", "cuando", "dónde", "donde", "cuánto", "cuanto",
        "por qué", "porque", "explica", "compara", "verifica", "contrasta", "investiga",
    )
    if any(marker in lowered for marker in current_markers + factual_markers):
        return True
    # A substantive declarative claim is research-worthy; ordinary conversational requests are not.
    return len(query.split()) >= 7 and any(token in lowered for token in (
        "la ciencia", "los científicos", "el gobierno", "los medios", "la nasa", "la oms",
        "la onu", "la iglesia", "los políticos", "la historia", "los expertos", "los datos",
        "según", "se dice", "afirman", "está demostrado", "fue creado", "ocurrió",
    ))


def _research_sync(query: str) -> dict:
    """Search and extract public pages through WebRouter's anonymous/free tier."""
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
            urls = [source["url"] for source in sources[:3]]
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
                        "note": "Se encontraron resultados, pero no se pudieron leer todas las páginas (" + type(exc).__name__ + ").",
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
            "note": "Búsqueda web no disponible en esta solicitud (" + type(exc).__name__ + ").",
        }


def _build_source_context(sources: list[dict]) -> str:
    if not sources:
        return "No se recibieron fuentes web verificables. No afirmes que se realizó una búsqueda exitosa."
    chunks = []
    for index, source in enumerate(sources, 1):
        body = source.get("content") or source.get("description") or "No se pudo extraer contenido."
        chunks.append(
            "FUENTE " + str(index) + "\n"
            + "Título: " + source.get("title", "") + "\n"
            + "URL: " + source.get("url", "") + "\n"
            + "Contenido recuperado:\n" + body[:4500]
        )
    return "\n\n".join(chunks)


def _client(provider: str, api_key: str) -> AsyncOpenAI:
    return AsyncOpenAI(
        api_key=api_key,
        base_url=PROVIDERS[provider]["base_url"],
        timeout=45.0,
        max_retries=1,
    )


async def _call_llm(provider: str, model: str, api_key: str, messages: list[dict], max_tokens: int = 1600) -> str:
    try:
        client = _client(provider, api_key)
        try:
            result = await client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=0.25,
                max_tokens=max_tokens,
            )
        finally:
            await client.close()
        answer = result.choices[0].message.content if result.choices else None
        if not isinstance(answer, str) or not answer.strip():
            raise HTTPException(status_code=502, detail="El proveedor devolvió una respuesta vacía.")
        return answer.strip()
    except HTTPException:
        raise
    except Exception as exc:
        # Never include credentials or request headers in client-visible errors.
        message = str(exc)
        status_code = getattr(exc, "status_code", None)
        if status_code in (401, 403):
            detail = "La clave API fue rechazada. Revisa que sea válida para el proveedor seleccionado."
        elif status_code == 429:
            detail = "El proveedor alcanzó su límite gratuito o de solicitudes. Espera o revisa la cuota."
        elif status_code:
            detail = "El proveedor LLM respondió con un error HTTP " + str(status_code) + "."
        else:
            detail = "No se pudo conectar con el proveedor LLM (" + type(exc).__name__ + ")."
        raise HTTPException(status_code=502, detail=detail) from None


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
        "client_side_llm_keys": True,
        "supported_providers": list(PROVIDERS.keys()),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/ready")
async def ready():
    return {"status": "ready", "app": "H27"}


@app.post("/test-llm")
async def test_llm(request: TestRequest):
    model = (request.model or PROVIDERS[request.provider]["default_model"]).strip()
    answer = await _call_llm(
        request.provider,
        model,
        request.api_key.strip(),
        [
            {"role": "system", "content": "Responde solo con: H27 conexión correcta."},
            {"role": "user", "content": "Prueba breve de conexión."},
        ],
        max_tokens=24,
    )
    return {"status": "ok", "provider": request.provider, "model": model, "message": "Conexión correcta con " + PROVIDERS[request.provider]["label"] + "."}


@app.post("/chat")
async def chat(request: ChatRequest):
    question = request.message.strip()
    if not question:
        raise HTTPException(status_code=422, detail="La consulta está vacía.")

    server_key = os.getenv("LLM_API_KEY", "").strip()
    api_key = server_key or (request.api_key or "").strip()
    provider = request.provider
    server_provider = os.getenv("LLM_PROVIDER", "").strip().lower()
    if server_key and server_provider in PROVIDERS:
        provider = server_provider
    model = (
        (os.getenv("LLM_MODEL", "").strip() if server_key else "")
        or (request.model or "").strip()
        or PROVIDERS[provider]["default_model"]
    )

    if not api_key:
        return {
            "status": "llm_not_configured",
            "answer": "No tengo motor LLM conectado. Para que pueda sintetizar y crear Perspectiva H27, configura una clave gratuita de Groq en Configuración. Tarda 30 segundos.",
            "sources": [],
            "research_status": "not_run",
            "model": None,
            "provider": provider,
            "confidence": "baja",
            "has_perspective": False,
            "llm_configured": False,
        }

    research_required = _requires_research(question)
    research = (
        await asyncio.to_thread(_research_sync, question)
        if research_required
        else {"status": "skipped", "provider": "none", "sources": [], "note": ""}
    )
    sources = research["sources"]

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for item in request.history[-8:]:
        messages.append({"role": item.role, "content": item.content[:3000]})

    if research_required:
        user_context = (
            "CONSULTA ACTUAL:\n" + question + "\n\n"
            + "RESULTADOS DE INVESTIGACIÓN WEB (evidencia preliminar, no hechos automáticamente ciertos):\n"
            + _build_source_context(sources) + "\n\n"
            + "Estado de búsqueda: " + research["status"] + ". "
            + (research.get("note", "") or "")
            + "\nEvalúa la procedencia, fecha, método, naturaleza primaria/secundaria y corroboración de cada fuente. "
            + "No atribuyas sesgos, financiación o intereses sin evidencia. Si la búsqueda no devolvió fuentes, dilo expresamente."
        )
    else:
        user_context = (
            "CONSULTA ACTUAL (conversación directa; no se hizo búsqueda web porque no era necesaria):\n"
            + question
        )

    messages.append({"role": "user", "content": user_context})
    answer = await _call_llm(provider, model, api_key, messages)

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
