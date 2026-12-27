"""Contradicciones léxicas aproximadas mediante Jaccard y polaridad."""
import re
from itertools import combinations
NEG={"no","nunca","ningun","ninguno","ninguna","not","never","none","neither"}
ANTI=[({"aumenta","increase","sube","crece"},{"disminuye","decrease","baja","cae"}),({"apoya","supports","confirma"},{"rechaza","refuta","denies","contradice"})]
def toks(s):return set(re.findall(r"[a-záéíóúñü]{2,}",s.lower()))
def opuestos(a,b):
 x,y=toks(a),toks(b)
 if bool(x&NEG)!=bool(y&NEG):return True
 return any((x&p and y&n) or (x&n and y&p) for p,n in ANTI)
def detectar_contradicciones(claims,umbral=.35):
 out=[]
 for a,b in combinations(claims,2):
  x,y=toks(a["texto"]),toks(b["texto"]); u=x|y; j=len(x&y)/len(u) if u else 0
  if j>=umbral and opuestos(a["texto"],b["texto"]):out.append({"claim_a":a,"claim_b":b,"jaccard":round(j,3),"fuente_a":a.get("fuente"),"fuente_b":b.get("fuente")})
 return out
