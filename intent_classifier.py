"""Clasificador de intención por reglas; no usa modelos externos."""
import re, unicodedata
SALUDOS=("hola","holi","hi","hello","buenas","buenos dias","buenas tardes","buenas noches","hey","que tal","como estas")
META=("quien eres","que haces","como funcionas","para que sirves","who are you","what are you","what do you do","how do you work")
def _normalizar(s):
 s=unicodedata.normalize("NFD",s.lower()); s="".join(c for c in s if unicodedata.category(c)!="Mn")
 return re.sub(r"[^a-z0-9 ]"," ",s)
def classify_intent(texto):
 t=re.sub(r"\s+"," ",_normalizar(texto)).strip()
 if any(t==x or (t.startswith(x+" ") and len(t.split())<=5) for x in SALUDOS): return "SALUDO"
 if any(t==x or t.startswith(x+" ") for x in META): return "META"
 return "CONSULTA"
