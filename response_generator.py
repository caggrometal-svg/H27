"""Respuestas concisas y dialogantes; fuentes visibles solo bajo solicitud."""
import re
import unicodedata

def solicita_fuentes(texto):
    s = unicodedata.normalize("NFD", texto.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return bool(re.search(r"\b(fuentes?|enlaces?|links?|citas?|referencias?|bibliografia|de donde lo sacas|evidencia documental)\b", s))

def generar_respuesta(pregunta, intent, resultados, fuentes, claims, contradicciones, confianza, history=None):
    if intent == "SALUDO":
        return "Hola. ¿Qué quieres revisar?"
    if intent == "META":
        p = pregunta.lower()
        if "online" in p or "conect" in p:
            return "Estoy disponible en esta sesión, pero no puedo verificar mi conexión por mí mismo. ¿Qué necesitas?"
        if "entiend" in p:
            return "Puedo seguir el contexto escrito, aunque no tengo comprensión general. ¿Qué quieres aclarar?"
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
        return "No pude consultar fuentes ahora. No puedo verificarlo con la información disponible."
    if solicita_fuentes(pregunta):
        from perspective_builder import construir_perspectiva
        lineas = ["CONTRASTE DE FUENTES"]
        for f in fuentes[:6]:
            titulo = f.get("title") or "Fuente"
            lineas.append(f"- [{f.get('tipo', 'DESCONOCIDA')}] {titulo}: {f.get('url', '')}")
        lineas.extend(["", "SÍNTESIS H27", construir_perspectiva(fuentes, claims, contradicciones),
                       f"CONFIANZA: {confianza.get('level', 'INDETERMINADA')}"])
        return "\n".join(lineas)
    if not claims:
        return "No puedo verificarlo con las fuentes disponibles."
    if contradicciones:
        return "Las fuentes discrepan. No hay base suficiente para una conclusión firme."
    textos, vistos = [], set()
    for claim in claims:
        frase = (claim.get("texto") or "").strip()
        if frase and frase.lower() not in vistos:
            vistos.add(frase.lower())
            textos.append(frase)
        if len(textos) == 1:
            break
    if not textos:
        return "No puedo verificarlo con las fuentes disponibles."
    if confianza.get("level") == "BAJA":
        return textos[0] + " La evidencia disponible es limitada."
    return textos[0]
