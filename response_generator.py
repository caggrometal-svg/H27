"""Respuesta fija de H27: evidencia, interpretación, especulación, perspectiva y límites."""
def generar_respuesta(pregunta, intent, resultados, fuentes, claims, contradicciones, confianza):
    if intent == "SALUDO":
        return "H27. Motor de análisis escéptico basado en reglas explícitas. Puedo contrastar afirmaciones con fuentes recuperadas; no tengo comprensión general."
    if intent == "META":
        return "H27 es un motor heurístico auditable: clasifica intención, construye búsquedas, etiqueta dominios, extrae afirmaciones y detecta contradicciones léxicas. No usa modelos generativos; sus límites son explícitos."
    if resultados.get("status") != "ok":
        perspectiva = "No pude buscar en fuentes externas tras 2 intentos. Incertidumbre: ALTA. Perspectiva H27: no emito perspectiva sin fuentes verificables. Motivo técnico: " + str(resultados.get("error", "sin resultados"))
    else:
        from perspective_builder import construir_perspectiva
        perspectiva = construir_perspectiva(fuentes, claims, contradicciones)
    hechos = "\n".join("- " + c["texto"] + " [" + c["tipo"] + "] — " + c["fuente"] for c in claims[:8])
    hechos = hechos or "No hay afirmaciones extraíbles suficientes en los snippets. No lo sé."
    tipos = ", ".join(sorted({f["tipo"] for f in fuentes})) or "ninguno"
    return ("HECHOS VERIFICABLES\n" + hechos
            + "\n\nINTERPRETACIÓN\nSe recuperaron " + str(len(fuentes))
            + " fuentes. Clasificación de procedencia: " + tipos
            + ". La etiqueta describe el dominio, no valida la veracidad."
            + "\n\nESPECULACIÓN\nNo presento hipótesis sin respaldo como hechos."
            + "\n\nPERSPECTIVA H27\n" + perspectiva
            + "\n\nCONFIANZA\n" + confianza["level"] + " (" + str(confianza["score"]) + ")"
            + "\n\nQUÉ FALTA\n"
            + ("Contrastar documentos primarios completos, fechas, métodos y corroboración independiente."
               if fuentes else "Fuentes accesibles y evidencia primaria; sin ellas no puedo concluir."))
