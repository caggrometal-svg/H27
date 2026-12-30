"""Extrae claims simples de snippets, sin NLP pesado."""
import re
HEDGES=("podría","podria","según","segun","al parecer","aparentemente","posiblemente","quizás","quizas","might","could","possibly","apparently","according to","may")
def extraer_claims(snippet,fuente):
 url=fuente.get("url","") if isinstance(fuente,dict) else str(fuente); out=[]
 cleaned = re.sub(r"(?m)^\s*[A-Za-z0-9_-]+_hero\s*$", "", str(snippet or ""))
 cleaned = re.sub(r"(?m)^\s*#{1,6}\s*.*$", "", cleaned)
 cleaned = re.sub(r"(?mi)^\s*updated:\s*.*$", "", cleaned)
 cleaned = re.sub(r"(?mi)^\s*research question:\s*.*$", "", cleaned)
 cleaned = re.sub(r"\n{2,}", " ", cleaned).strip()
 for s in re.split(r"(?<=[.!?])\s+",cleaned):
  s=s.strip()
  if len(s)<18:continue
  tipo="HEDGED" if any(h in s.lower() for h in HEDGES) else "ASSERTIVA"
  t=re.findall(r"[\wáéíóúñü-]+",s,re.I)
  verb=next((x for x in t[1:] if x.lower() in {"es","son","fue","fueron","tiene","tienen","causa","causan","is","are","was","were","has","have","causes"}),"")
  out.append({"texto":s,"tipo":tipo,"sujeto":t[0] if t else "","verbo":verb,"objeto":" ".join(t[t.index(verb)+1:]) if verb else " ".join(t[1:]),"fuente":url})
 return out
