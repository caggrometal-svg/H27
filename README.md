# H27 — Honestidad27

H27 es un motor de análisis heurístico propio. Separa hechos recuperados, interpretación, especulación e incertidumbre; consulta fuentes públicas y expone la procedencia y alineación léxica de cada fuente.

## Arquitectura

H27 utiliza exclusivamente un motor heurístico propio implementado en Python: clasificación de intención, construcción de consultas, búsqueda web, clasificación de dominios, extracción de afirmaciones, detección léxica de contradicciones y puntuación de confianza mediante Jaccard. No hay un proveedor generativo en la ruta de ejecución.

## Independencia

H27 no utiliza modelos de lenguaje externos. Todo el razonamiento se ejecuta en código Python auditable. No requiere claves de proveedores externos.

## Limitaciones conocidas

- Utiliza reglas heurísticas y coincidencia léxica; no posee comprensión semántica avanzada.
- La puntuación Jaccard puede descartar fuentes relevantes que expresen la misma idea con vocabulario distinto.
- Los snippets y títulos recuperados no equivalen a verificar el documento original completo.
- La clasificación de dominios describe procedencia, no demuestra veracidad ni independencia.
- El rate limiting en memoria se aplica por proceso y se reinicia al reiniciar la instancia.
- La APK debug debe instalarse y probarse en un dispositivo Android físico antes de certificar la experiencia móvil.

## Ejecución y pruebas

- API: FastAPI + Uvicorn.
- Búsqueda: Clawifi, con WebRouter como alternativa cuando el proveedor primario no responde.
- Despliegue: Render.
- Pruebas: `.github/workflows/tests.yml`.
- APK Android: `.github/workflows/build-apk.yml`.
