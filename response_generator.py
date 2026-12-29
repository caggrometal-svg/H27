"""Respuestas breves y dialogantes; el detalle documental solo aparece si se solicita."""
import re
import unicodedata

def solicita_fuentes(texto):
    s = unicodedata.normalize("NFD", texto.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return bool(re.search(r"\b(fuentes?|enlaces?|links?|citas?|referencias?|bibliografia|de donde lo sacas|evidencia documental)\b", s))

def generar_respuesta(pregunta, intent, resultados, fuentes, claims, contradicciones, confianza, history=None):
    if intent == "SALUDO":
        return "Hola. Estoy aquí para conversar y ayudarte a examinar lo que te interese. ¿Qué tienes en mente?"
    if intent == "META":
        p = pregunta.lower()
        if "online" in p or "conect" in p:
            return ("Estoy disponible para responderte en esta sesión. No puedo verificar por mí mismo "
                    "mi conexión ni garantizar que todos los servicios externos estén operativos. ¿Qué necesitas?")
        if "entiend" in p:
            return ("Puedo seguir el texto y el contexto que compartes, aunque no tengo comprensión general. "
                    "Dime qué quieres revisar y lo abordamos paso a paso.")
        if "funcion" in p or "haces" in p or "sirves" in p:
            return ("Soy H27, un motor local de análisis escéptico basado en reglas explícitas. "
                    "Puedo contrastar afirmaciones con información recuperada y señalar límites o contradicciones. "
                    "¿Qué quieres examinar?")
        return ("Soy H27, un motor local de análisis escéptico basado en reglas explícitas. "
                "Puedo conversar, examinar afirmaciones y contrastar evidencia disponible; no tengo comprensión "
                "general ni acceso autónomo garantizado a internet. ¿Qué te gustaría revisar?")
    if intent == "CORTESIA":
        p = pregunta.lower()
        if "gracias" in p:
            return "De nada. ¿Quieres revisar algo más?"
        if "adios" in p or "hasta luego" in p:
            return "Hasta luego. Cuando quieras, podemos continuar."
        return "De acuerdo. ¿Qué quieres revisar ahora?"

    if resultados.get("status") != "ok":
        return ("No pude consultar fuentes externas en este momento. No voy a inventar una conclusión; "
                "si quieres, vuelve a intentarlo o comparte material para analizarlo.")

    # Las fuentes se usan internamente. Solo se muestran si el usuario las pide.
    if solicita_fuentes(pregunta):
        from perspective_builder import construir_perspectiva
        perspectiva = construir_perspectiva(fuentes, claims, contradicciones)
        lineas = ["CONTRASTE DE FUENTES"]
        for f in fuentes[:8]:
            titulo = f.get("title") or f.get("url", "Fuente")
            lineas.append(f"- [{f.get('tipo', 'DESCONOCIDA')}] {titulo}: {f.get('url', '')}")
        lineas.append("\nSÍNTESIS H27")
        lineas.append(perspectiva)
        lineas.append(f"\nCONFIANZA: {confianza.get('level', 'INDETERMINADA')} ({confianza.get('score', 0)})")
        return "\n".join(lineas)

    if not claims:
        return ("No puedo verificarlo con las fuentes disponibles. Los resultados recuperados no contienen "
                "afirmaciones suficientemente claras para sostener una conclusión.")

    if contradicciones:
        return ("La información recuperada contiene afirmaciones en conflicto. Eso no demuestra por sí solo "
                "que una de ellas sea falsa. Necesito comparar el contexto, la fecha y la evidencia que respalda "
                "cada versión antes de concluir.")

    textos = []
    vistos = set()
    for c in claims:
        t = (c.get("texto") or "").strip()
        if t and t.lower() not in vistos:
            vistos.add(t.lower())
            textos.append(t)
        if len(textos) == 2:
            break
    if not textos:
        return "No puedo verificarlo con las fuentes disponibles."

    if confianza.get("level") == "BAJA":
        return ("La información recuperada apunta a lo siguiente: " + " ".join(textos)
                + " Aun así, la corroboración disponible es limitada; no lo tomaría como una conclusión firme.")
    return "La información recuperada indica: " + " ".join(textos) + " Si quieres, podemos profundizar en algún punto."
