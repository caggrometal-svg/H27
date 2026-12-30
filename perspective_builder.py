"""Plantillas para una síntesis explícita, sin fingir razonamiento generativo."""
def construir_perspectiva(fuentes, claims, contradicciones):
    n = len(fuentes)
    tipos = sorted({f.get("tipo", "DESCONOCIDA") for f in fuentes})
    if contradicciones:
        c = contradicciones[0]
        a, b = c["claim_a"], c["claim_b"]
        fa = next((f for f in fuentes if f["url"] == a.get("fuente")), {"tipo": "DESCONOCIDA"})
        fb = next((f for f in fuentes if f["url"] == b.get("fuente")), {"tipo": "DESCONOCIDA"})
        contexto = " La primera afirmación está marcada HEDGED y describe una concepción; no implica que la fuente la respalde." if a.get("tipo") == "HEDGED" else ""
        contexto += " La segunda afirmación está marcada HEDGED y requiere atribución contextual." if b.get("tipo") == "HEDGED" else ""
        return (
            f"Conflicto aparente: fuentes {fa['tipo']} presentan «{a['texto']}»; "
            f"fuentes {fb['tipo']} presentan «{b['texto']}». "
            + contexto + " La clasificación por dominio no resuelve el desacuerdo; faltan método, fecha y evidencia primaria comparable."
        )
    if {"OFICIAL", "ALTERNATIVA"}.issubset(set(tipos)):
        oficial = next(f for f in fuentes if f.get("tipo") == "OFICIAL")
        alternativa = next(f for f in fuentes if f.get("tipo") == "ALTERNATIVA")
        claim_oficial = next((c for c in claims if c.get("fuente") == oficial.get("url")), None)
        claim_alternativa = next((c for c in claims if c.get("fuente") == alternativa.get("url")), None)
        texto_oficial = claim_oficial["texto"] if claim_oficial else oficial.get("snippet", "sin afirmación extraíble")
        texto_alternativo = claim_alternativa["texto"] if claim_alternativa else alternativa.get("snippet", "sin afirmación extraíble")
        return (
            f"Contraste de procedencia: fuente OFICIAL ({oficial['url']}) aporta «{texto_oficial}»; "
            f"fuente ALTERNATIVA ({alternativa['url']}) aporta «{texto_alternativo}». "
            "La procedencia no determina la verdad: la etiqueta ALTERNATIVA no demuestra falsedad "
            "ni la etiqueta OFICIAL garantiza verdad. La afirmación requiere corroboración mediante "
            "documentos originales y evidencia independiente."
        )
    if n < 2 or not claims:
        return f"Con {n} fuentes y tipos {', '.join(tipos) if tipos else 'ninguno'}, no puedo construir Perspectiva sólida. Falta corroboración independiente, contenido íntegro y/o evidencia primaria."
    principal = claims[0]
    return (
        f"Las {n} fuentes consultadas ({', '.join(tipos)}) convergen parcialmente "
        f"en torno a «{principal['texto']}». La procedencia no determina la verdad: "
        "se deben comparar documentos originales, método, datos, fecha, replicación, "
        "conflictos de interés e independencia entre autores y organizaciones. "
        "La coincidencia textual por sí sola no demuestra causalidad ni exactitud."
    )
