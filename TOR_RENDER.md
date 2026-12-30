# H27: búsqueda dual con Tor en Render

## Diseño

- La búsqueda convencional continúa usando MCP, WebRouter, DuckDuckGo y Bing.
- La búsqueda Tor es un módulo separado (`tor_search.py`) que consulta el índice Ahmia a través de un SOCKS5 local.
- Solo se incorporan resultados cuyo destino sea HTTP(S) y cuyo host termine en `.onion`.
- H27 no abre ni ejecuta las páginas encontradas: entrega sus enlaces y fragmentos al flujo de análisis existente.
- El motor conversacional, la clasificación de intención y la generación de respuestas no se modifican.

## Activación

Tor está **desactivado por defecto**. El contenedor instala el binario Tor, pero solo inicia el proceso cuando se configura:

- `H27_TOR_ENABLED=true`: inicia el cliente Tor local y activa la búsqueda Ahmia.
- `H27_TOR_SOCKS_URL=socks5h://127.0.0.1:19050`: proxy SOCKS5 con resolución remota; valor predeterminado.
- `H27_AHMIA_ONION_URL=http://juhanurmihxlp77nkq76byazcldy2hlmovfu2epvl5ankdibsot4csyd.onion`: índice onion; solo se aceptan hosts `.onion`.

No se expone el puerto 19050 públicamente: el SOCKS escucha únicamente en loopback dentro del contenedor.

## Despliegue controlado

1. Revisar y aprobar la rama/PR.
2. Desplegar en un servicio de prueba, no en producción.
3. Confirmar en logs que Tor completa el bootstrap y que el SOCKS local responde.
4. Probar una consulta normal y otra con resultados Ahmia, verificando que los enlaces onion no se mezclan con resultados convencionales sin etiquetar.
5. Solo después, habilitar `H27_TOR_ENABLED=true` en el servicio de producción con autorización explícita.

## Límites y seguridad

- Tor no certifica la veracidad, legalidad ni seguridad de los sitios.
- Ahmia indexa una parte de los servicios onion públicos; no representa toda la red Tor.
- El cliente usa SOCKS5 local en `127.0.0.1:19050`; no se publica ni se acepta un proxy SOCKS remoto.
- La consulta Tor dispone de hasta 18 segundos para absorber el arranque de circuitos; la búsqueda convencional sigue independiente.
- Un HTML vacío o no reconocido de Ahmia se marca como respuesta no interpretable, nunca como «conectado sin coincidencias».
- La disponibilidad depende del bootstrap de Tor, del índice Ahmia y de los límites de salida de Render.
- En Render Free el proceso Tor consume memoria, CPU y conexiones adicionales. Si Tor falla, la búsqueda convencional debe seguir funcionando.
- No se debe presentar H27 como anónimo de extremo a extremo: el usuario sigue conectándose a Render y el servicio conserva sus propias obligaciones de registro y seguridad.