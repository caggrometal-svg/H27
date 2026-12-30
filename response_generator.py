"""Respuestas concisas y dialogantes; claims sujetos a respaldo verificable."""
import re
import unicodedata
from urllib.parse import urlparse

PATRONES_NO_CONFIABLES = ("parodia", "satira", "onion", "fringe", "conspiracy")
TIPOS_RESPALDO_DIRECTO = {"OFICIAL", "PRIMARIA", "CORPORATIVA"}
RESPUESTA_NO_VERIFICABLE = "No puedo verificarlo con las fuentes disponibles."


def solicita_fuentes(texto):
    s = unicodedata.normalize("NFD", texto.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return bool(re.search(r"\b(fuentes?|enlaces?|links?|citas?|referencias?|bibliografia|de donde lo sacas|evidencia documental)\b", s))


def _dominio(url):
    return (urlparse(str(url or "")).hostname or "").lower().removeprefix("www.")


def _fuente_no_confiable(fuente):
    url = str((fuente or {}).get("url", "")).lower()
    host = _dominio(url)
    return any(p in host or p in url for p in PATRONES_NO_CONFIABLES)


def _respaldo_claim(claim, fuentes, confianza, claims):
    """Exige fuente primaria/oficial/corporativa o dos dominios distintos con el mismo claim.

    La puntuación global de alineación no sustituye evidencia para una afirmación
    individual. La clasificación de dominio es orientativa, no certifica verdad.
    Los dominios sospechosos se excluyen siempre.
    """
    url = str(claim.get("fuente", ""))
    fuente = next((f for f in fuentes if str(f.get("url", "")) == url), {})
    if _fuente_no_confiable(fuente) or _fuente_no_confiable({"url": url}):
        return False
    if fuente.get("tipo") in TIPOS_RESPALDO_DIRECTO:
        return True

    texto = re.sub(r"\W+", " ", unicodedata.normalize("NFKC", str(claim.get("texto", ""))).lower()).strip()
    dominios = set()
    for otro in claims:
        otro_texto = re.sub(r"\W+", " ", unicodedata.normalize("NFKC", str(otro.get("texto", ""))).lower()).strip()
        otro_url = str(otro.get("fuente", ""))
        if texto and otro_texto == texto and otro_url and not _fuente_no_confiable({"url": otro_url}):
            dominio = _dominio(otro_url)
            if dominio:
                dominios.add(dominio)
    if len(dominios) >= 2:
        return True
    # A global lexical score is not evidence for this individual claim.
    return False


def _sintesis_fuente_oficial(fuentes):
    for fuente in fuentes or []:
        host = _dominio(fuente.get("url", ""))
        titulo = str(fuente.get("title") or "").strip()
        if host == "ahmia.fi" or host.endswith(".ahmia.fi"):
            return (
                f"La fuente oficial consultada es Ahmia — {titulo} ({fuente.get('url', '')}). "
                "El título la identifica como un buscador de servicios ocultos de Tor. "
                "Esto no verifica la seguridad ni la legitimidad de los sitios .onion encontrados."
            )
    return RESPUESTA_NO_VERIFICABLE


def generar_respuesta(pregunta, intent, resultados, fuentes, claims, contradicciones, confianza, history=None):
    if intent == "SALUDO":
        return "Hola. ¿Qué quieres revisar?"
    if intent == "META":
        p = unicodedata.normalize("NFD", pregunta.lower())
        p = "".join(c for c in p if unicodedata.category(c) != "Mn")
        if "nombre" in p or "llamas" in p or "who are you" in p or "what is your name" in p or "what's your name" in p:
            return "Soy H27, Honestidad27. ¿Qué quieres consultar?"
        if "online" in p or "conect" in p:
            return "Sí, estoy disponible. Recibí tu mensaje y el servidor está respondiendo ahora. ¿Qué necesitas revisar?"
        if any(x in p for x in ("que sigue", "qe sige", "qe sigue", "que sige", "ke sigue", "y ahora", "continuamos", "como seguimos")):
            return "Dime qué tema quieres revisar. Puedo continuar desde el contexto de esta conversación."
        if "entiend" in p:
            return "Puedo seguir el contexto escrito y mantener el hilo de la conversación. ¿Qué quieres aclarar?"
        if "funcion" in p or "haces" in p or "sirves" in p:
            return "Soy H27, un motor local de análisis escéptico. Contrasto afirmaciones con evidencia disponible."
        return "Soy H27, un motor local de análisis escéptico. Puedo analizar afirmaciones y contrastar evidencia disponible."
    if intent == "CORTESIA":
        p = pregunta.lower()
        if "gracias" in p:
            return "De nada."
        if "adios" in p or "hasta luego" in p:
            return "Hasta luego."
        return "De acuerdo."
    if resultados.get("status") != "ok":
        return "No pude consultar fuentes ahora. " + RESPUESTA_NO_VERIFICABLE
    if solicita_fuentes(pregunta):
        from perspective_builder import construir_perspectiva
        lineas = ["CONTRASTE DE FUENTES"]
        for f in fuentes[:6]:
            titulo = f.get("title") or "Fuente"
            tipo = "NO_CONFIABLE" if _fuente_no_confiable(f) else f.get("tipo", "DESCONOCIDA")
            lineas.append(f"- [{tipo}] {titulo}: {f.get('url', '')}")
        claims_respaldo = [c for c in claims if _respaldo_claim(c, fuentes, confianza, claims)]
        variaciones = [x for x in contradicciones if x.get("tipo") == "temporal_variation"]
        contradicciones_reales = [x for x in contradicciones if x.get("tipo") != "temporal_variation"]
        if variaciones and not contradicciones_reales:
            variacion = max(variaciones, key=lambda x: max(x.get("timestamp_a", ""), x.get("timestamp_b", "")))
            reciente = variacion["claim_b"] if variacion.get("timestamp_b", "") >= variacion.get("timestamp_a", "") else variacion["claim_a"]
            marca = max(variacion.get("timestamp_a", ""), variacion.get("timestamp_b", ""))
            sintesis = (f"Según la marca temporal más reciente ({marca}), {reciente.get('texto', '').strip()}"
                        if _respaldo_claim(reciente, fuentes, confianza, claims)
                        else RESPUESTA_NO_VERIFICABLE)
        else:
            sintesis = (construir_perspectiva(fuentes, claims_respaldo, contradicciones_reales)
                        if claims_respaldo else _sintesis_fuente_oficial(fuentes))
        lineas.extend(["", "SÍNTESIS H27", sintesis,
                       f"CONFIANZA: {confianza.get('level', 'INDETERMINADA')}"])
        return "\n".join(lineas)
    if not claims:
        return RESPUESTA_NO_VERIFICABLE
    variaciones = [x for x in contradicciones if x.get("tipo") == "temporal_variation"]
    contradicciones_reales = [x for x in contradicciones if x.get("tipo") != "temporal_variation"]
    if contradicciones_reales:
        return "Las fuentes discrepan. No hay base suficiente para una conclusión firme."
    if variaciones:
        variacion = max(variaciones, key=lambda x: max(x.get("timestamp_a", ""), x.get("timestamp_b", "")))
        a, b = variacion["claim_a"], variacion["claim_b"]
        reciente = b if variacion.get("timestamp_b", "") >= variacion.get("timestamp_a", "") else a
        marca = max(variacion.get("timestamp_a", ""), variacion.get("timestamp_b", ""))
        if _respaldo_claim(reciente, fuentes, confianza, claims):
            return f"Según la marca temporal más reciente ({marca}), {reciente.get('texto', '').strip()}"
        return RESPUESTA_NO_VERIFICABLE
    for claim in claims:
        frase = (claim.get("texto") or "").strip()
        if frase and _respaldo_claim(claim, fuentes, confianza, claims):
            if confianza.get("level") == "BAJA":
                return frase + " La evidencia disponible es limitada."
            return frase
    return RESPUESTA_NO_VERIFICABLE
