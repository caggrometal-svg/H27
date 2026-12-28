# H27 — Honestidad27

H27 es un motor de análisis heurístico propio. Separa hechos recuperados, interpretación, especulación e incertidumbre; consulta fuentes públicas y expone la procedencia y alineación léxica de cada fuente.

## Arquitectura

H27 utiliza exclusivamente un motor heurístico propio implementado en Python: clasificación de intención, construcción de consultas, búsqueda web, clasificación de dominios, extracción de afirmaciones, detección léxica de contradicciones y puntuación de confianza mediante Jaccard. No hay un proveedor generativo en la ruta de ejecución.

## Independencia

H27 no utiliza modelos de lenguaje externos. Todo el razonamiento se ejecuta en código Python auditable. No requiere claves de proveedores externos.

## Limitaciones conocidas

- Utiliza reglas heurísticas y coincidencia léxica; no posee comprensión semántica avanzada.
- Jaccard mide coincidencia léxica, no equivalencia semántica; puede confundir diferencias de vocabulario con diferencias de significado.
- Los snippets y títulos recuperados no equivalen a verificar el documento original completo.
- La puntuación de confianza es una heurística explicable, no una probabilidad científica de que una afirmación sea verdadera.
- La clasificación de dominios describe procedencia, no demuestra veracidad ni independencia.
- El rate limiting en memoria se aplica por proceso y se reinicia al reiniciar la instancia.
- La APK debug debe instalarse y probarse en un dispositivo Android físico antes de certificar la experiencia móvil.

## Dependencias

H27 usa las siguientes dependencias directas:

- `fastapi`, `uvicorn[standard]` — framework web y servidor ASGI.
- `httpx` — cliente HTTP para solicitudes externas.
- `webrouter` — librería de búsqueda HTTP pública sin API key, usada como fallback de Clawifi.
- `pytest` — dependencia de desarrollo y pruebas automatizadas; no participa en la ejecución de producción.

H27 NO utiliza proveedores de modelos de lenguaje (LLM) externos. No hay Groq, OpenRouter, Gemini, OpenAI, Anthropic, HuggingFace ni equivalente en dependencias ni en código. Todo el razonamiento se ejecuta en Python auditable.

Cualquier dependencia transitiva introducida por `webrouter` es responsabilidad de esa librería y se documenta en su propio repositorio.

## Ejecución y pruebas

- API: FastAPI + Uvicorn.
- Búsqueda: Clawifi, con WebRouter como alternativa cuando el proveedor primario no responde.
- Despliegue: Render.
- Pruebas: `.github/workflows/tests.yml`.
- APK Android: `.github/workflows/build-apk.yml`; se compila únicamente después de que `H27 Tests and Production Verification` apruebe C1–C12 en `main`, y utiliza exactamente el commit verificado.
