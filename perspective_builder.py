"""Plantillas para una síntesis explícita, sin fingir razonamiento generativo."""
def construir_perspectiva(fuentes,claims,contradicciones):
 n=len(fuentes); tipos=sorted({f.get("tipo","DESCONOCIDA") for f in fuentes})
 if contradicciones:
  c=contradicciones[0];a,b=c["claim_a"],c["claim_b"]
  fa=next((f for f in fuentes if f["url"]==a.get("fuente")),{"tipo":"DESCONOCIDA"})
  fb=next((f for f in fuentes if f["url"]==b.get("fuente")),{"tipo":"DESCONOCIDA"})
  return f"Conflicto: fuentes {fa['tipo']} sostienen «{a['texto']}»; fuentes {fb['tipo']} sostienen «{b['texto']}». La clasificación por dominio no resuelve el desacuerdo; faltan método, fecha y evidencia primaria comparable."
 if n<2 or not claims:
  return f"Con {n} fuentes y tipos {', '.join(tipos) if tipos else 'ninguno'}, no puedo construir Perspectiva sólida. Falta corroboración independiente, contenido íntegro y/o evidencia primaria."
 principal=claims[0]
 return f"Las {n} fuentes consultadas ({', '.join(tipos)}) convergen parcialmente en torno a «{principal['texto']}». Pesan más las fuentes PRIMARIA u OFICIAL cuando existen por su acceso potencial a datos y documentos originales; la etiqueta no garantiza exactitud ni independencia."
