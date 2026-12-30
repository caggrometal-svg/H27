"""Clasificación orientativa por dominio; no certifica veracidad."""
from urllib.parse import urlparse
PESOS={"OFICIAL":0.5,"PRIMARIA":0.5,"MEDIATICA":0.5,"ALTERNATIVA":0.5,"CORPORATIVA":0.5,"INDICE":0.5,"DESCONOCIDA":0.5}
MEDIOS={"reuters.com","apnews.com","bbc.com","bbc.co.uk","theguardian.com","nytimes.com","washingtonpost.com","elpais.com","latercera.com","emol.com","biobiochile.cl","dw.com","france24.com","cnn.com","npr.org"}
ALTERNATIVAS={"medium.com","substack.com","reddit.com","wordpress.com","blogspot.com","ifmnoticias.com"}
INDICES={"ahmia.fi"}
SERVICIOS_OFICIALES={"torproject.org"}
CORPORATIVAS={"microsoft.com","apple.com","google.com","amazon.com","tesla.com","pfizer.com","moderna.com","boeing.com","lockheedmartin.com","meta.com","x.com","ibm.com","intel.com","nvidia.com","coca-colacompany.com","pepsico.com","exxonmobil.com","shell.com","bp.com","visa.com","mastercard.com","paypal.com"}
def clasificar_url(url):
 host=(urlparse(url).hostname or "").lower().removeprefix("www.")
 oficial=host.endswith((".gov",".gov.uk",".gov.au",".gov.ca",".edu",".edu.au",".int",".europa.eu")) or host in {"who.int","un.org","europa.eu","gob.cl","bcn.cl","aegh.org"}
 if any(host==d or host.endswith("."+d) for d in INDICES):tipo="INDICE"
 elif oficial or any(host==d or host.endswith("."+d) for d in SERVICIOS_OFICIALES):tipo="OFICIAL"
 elif any(x in host for x in ("arxiv.org","pubmed.ncbi.nlm.nih.gov","doi.org","zenodo.org","osf.io","scielo.org")) or url.lower().endswith(".pdf"):tipo="PRIMARIA"
 elif any(host==d or host.endswith("."+d) for d in MEDIOS):tipo="MEDIATICA"
 elif any(host==d or host.endswith("."+d) for d in ALTERNATIVAS):tipo="ALTERNATIVA"
 elif any(host==d or host.endswith("."+d) for d in CORPORATIVAS):tipo="CORPORATIVA"
 else:tipo="DESCONOCIDA"
 return {"url":url,"tipo":tipo,"peso":PESOS[tipo]}
