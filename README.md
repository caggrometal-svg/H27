# H27 — Honestidad27

H27 es una IA híbrida: combina un modelo generativo de lenguaje con un núcleo Python dedicado a investigación web, procedencia de fuentes, extracción de afirmaciones y detección de contradicciones.

## Arquitectura

1. **Capa cognitiva:** Groq sirve OpenAI GPT-OSS 120B (openai/gpt-oss-120b) con esfuerzo de razonamiento alto. Comprende lenguaje natural, mantiene diálogo contextual y redacta respuestas.
2. **Orquestador Python:** clasifica intenciones, construye consultas y ejecuta búsqueda web. Conserva el control del flujo y no delega la verificación al modelo.
3. **Capa de evidencia:** clasifica dominios, extrae afirmaciones, detecta contradicciones y calcula señales heurísticas de confianza.
4. **Síntesis fundamentada:** el modelo recibe un paquete acotado de fuentes y afirmaciones. Debe citar únicamente las referencias recibidas, reconocer discrepancias y distinguir conocimiento general de hechos contrastados.
5. **Degradación segura:** si Groq no está configurado o no responde, H27 utiliza la respuesta local Python y marca claramente que no se usó el modelo generativo.

## Clave API y seguridad

- El usuario puede introducir su propia clave Groq desde la interfaz. Se conserva en sessionStorage durante la sesión del navegador; no se escribe en localStorage, repositorio ni base de datos.
- Como alternativa, el administrador puede configurar H27_GROQ_API_KEY como variable secreta del servicio Render. El backend informa solo si existe una clave, nunca su valor.
- La clave de sesión viaja por HTTPS en X-Groq-API-Key al proxy /llm/chat. El backend la mantiene solo durante la solicitud y la reenvía a Groq; no la persiste.
- El proxy fija proveedor, modelo y parámetros; limita el tamaño de los mensajes y aplica un límite separado de solicitudes.
- No usar la clave en equipos compartidos. Una clave introducida en el navegador sigue siendo accesible para código ejecutado en esa sesión; un dispositivo comprometido o una vulnerabilidad XSS puede exponerla.
- El uso del modelo depende del plan, límites y precios vigentes de Groq. No se promete gratuidad ni se genera consumo hasta que el usuario configure la clave y envíe una consulta.

## Limitaciones conocidas

- GPT-OSS 120B es un modelo generativo; puede equivocarse, alucinar o interpretar mal una pregunta. El razonamiento alto mejora el análisis, pero no garantiza verdad.
- La investigación lee hasta cuatro páginas públicas y dos páginas .onion por consulta, cuando los transportes están disponibles. Admite HTML, texto, JSON, CSV y texto de hasta cuatro páginas de PDF pequeño; los PDF escaneados sin capa de texto no tienen OCR. No ejecuta JavaScript. Limita tamaño, redirecciones y destinos internos. No equivale a una auditoría completa de cada sitio.
- La puntuación de confianza Python es una heurística explicable, no una probabilidad científica.
- La clasificación de dominios describe procedencia, no demuestra veracidad ni independencia. Ahmia se clasifica como índice, no como autoridad ni fuente primaria.
- Ninguna categoría (oficial, primaria, mediática, alternativa o corporativa) recibe credibilidad automática. Las afirmaciones factuales requieren corroboración entre dominios independientes; los subdominios de una misma organización cuentan como una sola procedencia.
- El rate limiting en memoria se aplica por proceso y se reinicia al reiniciar la instancia.
- El proxy inicial integra Groq y un modelo fijo. La abstracción multi-proveedor (OpenRouter/Gemini) queda como ampliación, no como fallback automático.
- La APK debug debe instalarse y probarse en un dispositivo Android físico antes de certificar la experiencia móvil.

## Dependencias

H27 usa las siguientes dependencias directas:

- `fastapi`, `uvicorn[standard]` — framework web y servidor ASGI.
- `httpx` — cliente HTTP para solicitudes externas.
- `webrouter` — librería de búsqueda HTTP pública sin API key, usada como fallback de Clawifi.
- `pytest` — dependencia de desarrollo y pruebas automatizadas; no participa en la ejecución de producción.

El acceso a Groq usa HTTPX, ya incluido como dependencia directa. No se instala un SDK adicional. Una clave de servidor solo existe si el administrador configura H27_GROQ_API_KEY en Render.

Cualquier dependencia transitiva introducida por `webrouter` es responsabilidad de esa librería y se documenta en su propio repositorio.

## Ejecución y pruebas

- API: FastAPI + Uvicorn.
- Búsqueda: Clawifi, con WebRouter como alternativa cuando el proveedor primario no responde.
- Despliegue: Render.
- Pruebas: `.github/workflows/tests.yml`.
- APK Android: `.github/workflows/build-apk.yml`; el flujo automático compila solo después de que `H27 Tests and Production Verification` termine en verde para el mismo commit de `main`. `workflow_dispatch` es un override manual para emergencias y debe quedar justificado en la ejecución.

## APK: política de compilación y caché

- El APK automático solo se compila tras el resultado `success` de `H27 Tests and Production Verification` en `main`, comprobando que el SHA del CI coincide con el commit que se compila.
- No existe disparador automático por `push` ni disparador manual para el workflow de APK.
- No existe disparador manual ni bypass: el APK solo puede compilarse después de que CI termine en verde para el mismo commit de `main`.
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

- Si Redis pierde conexión, el limitador de solicitudes pasa a memoria local acotada en vez de bloquear el chat con HTTP 503; /health y /ready muestran el modo degradado.
