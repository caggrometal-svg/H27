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
- APK Android: `.github/workflows/build-apk.yml`; el flujo automático compila solo después de que `H27 Tests and Production Verification` termine en verde para el mismo commit de `main`. `workflow_dispatch` es un override manual para emergencias y debe quedar justificado en la ejecución.

## APK: política de compilación y caché

- El APK automático solo se compila tras el resultado `success` de `H27 Tests and Production Verification` en `main`, comprobando que el SHA del CI coincide con el commit que se compila.
- No existe disparador automático por `push` para el workflow de APK.
- `workflow_dispatch` es un override manual reservado para emergencias. Quien lo ejecute debe registrar el motivo y comprobar manualmente el estado de CI antes de distribuir el APK.
- En cada compilación, el workflow sustituye el identificador de caché de Capacitor por `build-<SHA-corto>`. Así cada APK solicita un documento WebView con una URL distinta y evita reutilizar el identificador fijo de compilaciones anteriores.

## Auditoría de dependencias

- El proyecto Android utiliza `package-lock.json`; instalar con `npm ci`, no con `npm install` en los builds reproducibles.
- Ejecutar `npm audit --audit-level=high` para dependencias JavaScript.
- Ejecutar `pip-audit -r requirements.txt` para dependencias Python.
- El override de `tar` bajo `@capacitor/cli` mantiene una versión corregida frente al aviso de seguridad detectado por npm. El CI valida la instalación bloqueada y la carga de Capacitor CLI antes de aceptar el resultado de la auditoría.

## Health check de Render

El endpoint de producción es `https://h27.onrender.com/health` y debe responder HTTP 200.

### Configuración mediante Render Dashboard

1. Abrir el servicio **H27**: https://dashboard.render.com/web/srv-dcoau92vcj2c73fuoib0
2. Entrar en **Settings**.
3. Buscar **Health Checks** y pulsar **Edit**.
4. Establecer el path `/health`.
5. Guardar los cambios y volver a consultar la configuración del servicio para confirmar que `healthCheckPath` ya no está vacío.

### Configuración mediante Render API

Requiere una API key de Render con permiso de escritura sobre el servicio. No guardar la clave en el repositorio, en el workflow ni en el README.

```bash
curl --request PATCH \
  --url "https://api.render.com/v1/services/srv-dcoau92vcj2c73fuoib0" \
  --header "Authorization: Bearer $RENDER_API_KEY" \
  --header "Content-Type: application/json" \
  --data '{"healthCheckPath":"/health"}'
```

Después del cambio, consultar el servicio mediante la API o el Dashboard y confirmar que `healthCheckPath` sea `/health`. La presencia de `healthCheckPath: /health` en `render.yaml` no demuestra por sí sola que la configuración real del servicio ya se haya actualizado.

El workflow `.github/workflows/tests.yml` incluye un job de producción que comprueba que `GET /health` responde HTTP 200. Este chequeo se omite en eventos `pull_request` para no confundir el estado de producción con el de una rama no desplegada.
