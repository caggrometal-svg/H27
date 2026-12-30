"""Construye búsquedas con tokens, stopwords y frecuencia, preservando tickers."""
import re, unicodedata
from collections import Counter

STOP=set("""a al algo algunas algunos ante antes como con contra cual cuando de del desde donde dos el ella ellas ellos en entre era eres es esa esas ese esta estaba estado estas este esto fue fueron ha habia han hasta hay la las le les lo los mas me mi mis mucha muchas mucho muchos muy nada ni no nos o os otra otras otro otros para pero poca poco por porque que quien se sea ser si sin sobre su sus te tiene tienen toda todas todo todos tu tus un una unas uno unos y ya an and are as at be been being but by can could did do does for from had has have he her here him his how i if in into is it its me more most my no nor not of on once only or other our out over she should so some than that the their them then there these they this those to too up us was we were what when where which who why will with you your busca buscar buscame dame muestra muestrame consulta consultar investiga investigar revisa revisar fuente fuentes verificable verificables informacion evidencia documental enlace enlaces referencia referencias sobre""".split())

TICKER_RE = re.compile(r"(?<![A-Z0-9])[A-Z0-9]{1,5}:[A-Z]{2,4}(?![A-Z0-9])", re.I)


def construir_query(texto,top_n=10):
 s=unicodedata.normalize("NFKD",texto.lower()); s="".join(c for c in s if not unicodedata.combining(c))
 tokens=re.findall(r"[a-z0-9]{2,}",s); ts=[x for x in tokens if x not in STOP and len(x)>=3]
 if not ts:
  resultado = " ".join(tokens[:top_n])
 else:
  freq=Counter(ts); pos={x:ts.index(x) for x in freq}
  resultado = " ".join(sorted(freq,key=lambda x:(-freq[x],pos[x]))[:max(1,top_n)])
 tickers = TICKER_RE.findall(str(texto))
 for ticker in tickers:
  if ticker.lower() not in resultado.lower().split():
   resultado = (resultado + " " + ticker).strip()
 return resultado
