"""Puntuación transparente, acotada entre cero y uno."""
def puntuar_confianza(claims,fuentes,contradicciones):
 s=.5
 s+=.1*sum(1 for f in fuentes if f.get("tipo") in {"PRIMARIA","OFICIAL"})
 if contradicciones:s-=.15
 tipos=[f.get("tipo") for f in fuentes]
 if tipos and all(t=="ALTERNATIVA" for t in tipos) and not any(t in {"PRIMARIA","OFICIAL"} for t in tipos):s-=.1
 if not fuentes:s-=.2
 s=max(0.,min(1.,s)); nivel="BAJA" if s<.35 else "MEDIA" if s<=.70 else "ALTA"
 return {"valor":round(s,2),"nivel":nivel}
