"""Puntuación de confianza basada en acuerdo verificable e independencia."""
import logging
from urllib.parse import urlparse

from query_builder import construir_query

UMBRAL_ALINEACION = 0.15
META_CONFIDENCE = 0.5
_LOG = logging.getLogger("h27.confidence")


def _terminos(texto):
    return set(construir_query(str(texto or ""), top_n=100).split())


def _jaccard(a, b):
    ta, tb = _terminos(a), _terminos(b)
    union = ta | tb
    return len(ta & tb) / len(union) if union else 0.0


def _texto_fuente(fuente):
    return str(
        fuente.get("page_text") or fuente.get("snippet")
        or fuente.get("index_snippet") or fuente.get("title") or ""
    )


_MULTI_LABEL_SUFFIXES = {
    "co.uk", "org.uk", "gov.uk", "ac.uk", "com.au", "net.au",
    "org.au", "edu.au", "gov.au", "co.nz", "org.nz", "co.jp",
    "com.br", "com.mx", "com.ar", "com.cl", "com.co", "co.in",
    "com.sg", "com.tr", "com.cn", "com.tw", "com.hk",
}


def _independence_domain(host):
    host = str(host or "").lower().removeprefix("www.").rstrip(".")
    labels = host.split(".")
    if len(labels) <= 2:
        return host
    suffix = ".".join(labels[-2:])
    return ".".join(labels[-3:]) if suffix in _MULTI_LABEL_SUFFIXES else suffix


def puntuar_confianza(claims, fuentes, contradicciones, claim_principal=None,
                      intent="FACTUAL"):
    """Calcula confianza FACTUAL; META es fija y no depende de fuentes."""
    if str(intent or "FACTUAL").upper() == "META":
        return {
            "score": META_CONFIDENCE, "level": "MEDIA", "intent": "META",
            "agreement": None, "independence": None, "breakdown": [],
            "contradicciones_aplicadas": 0, "fuentes_totales": 0,
            "fuentes_alineadas": 0, "fuentes_descartadas": 0,
        }

    fuentes = list(fuentes or [])
    claims = list(claims or [])
    contradicciones = list(contradicciones or [])
    total = len(fuentes)
    principal = claim_principal or (claims[0].get("texto", "") if claims else "")
    claims_por_fuente = {}
    for claim in claims:
        url = claim.get("fuente")
        if url:
            claims_por_fuente.setdefault(url, []).append(str(claim.get("texto", "")))

    breakdown, alineadas, domains, independent_texts = [], [], set(), []
    for fuente in fuentes:
        url = str(fuente.get("url", ""))
        tipo = str(fuente.get("tipo", "DESCONOCIDA"))
        contenido_claims = claims_por_fuente.get(url, [])
        # Una fuente puede aportar varias afirmaciones distintas. Medirlas
        # concatenadas diluye la coincidencia; se toma la mejor afirmación
        # individual de esa fuente, sin cambiar el umbral de alineación.
        j = max((_jaccard(principal, claim) for claim in contenido_claims), default=0.0)
        aligned = bool(contenido_claims and j > UMBRAL_ALINEACION)
        domain = _independence_domain(urlparse(url).hostname or "")
        independent = False
        if aligned:
            alineadas.append(fuente)
            source_text = _texto_fuente(fuente)
            source_tokens = _terminos(source_text)
            duplicate_content = (
                len(source_tokens) >= 3
                and any(_jaccard(source_text, previous) >= 0.90 for previous in independent_texts)
            )
            independent = bool(domain and domain not in domains and not duplicate_content)
            if independent:
                domains.add(domain)
                if source_text:
                    independent_texts.append(source_text)
                reason = f"claim_alineado: jaccard {j:.3f}; dominio y contenido distintos"
            elif duplicate_content:
                reason = "contenido duplicado: no cuenta como corroboración independiente"
            else:
                reason = "dominio repetido o no identificable: no cuenta como independiente"
        else:
            reason = "sin_claim_verificable" if not contenido_claims else f"claim_no_alineado: jaccard {j:.3f}"
        breakdown.append({
            "fuente": url, "tipo": tipo, "peso": float(fuente.get("peso", 0.0) or 0.0),
            "jaccard": round(j, 3), "aporte": 0.0,
            "aplica": aligned, "alineada": aligned, "independiente": independent,
            "razon": reason,
        })
        _LOG.debug("confidence source=%s aligned=%s jaccard=%.4f", url, aligned, j)

    agreement = len(alineadas) / total if total else 0.0
    independence = min(len(domains) / 3, 1.0)
    # Domain category is provenance metadata, not a truth score. Do not
    # award extra credibility to government, corporate, media or alternative labels.
    trust_factor = 1.0 if alineadas else 0.0
    contradictions_applied = sum(
        1 for item in contradicciones if item.get("tipo") != "temporal_variation"
    )
    contradiction_penalty = min(0.15 * contradictions_applied, 0.60)
    score = round(agreement * independence * (1.0 - contradiction_penalty), 2)
    level = "BAJA" if score < 0.35 else "MEDIA" if score <= 0.70 else "ALTA"
    return {
        "score": score, "level": level, "intent": "FACTUAL",
        "agreement": round(agreement, 3),
        "independence": round(independence, 3),
        "trust_factor": round(trust_factor, 3),
        "breakdown": breakdown,
        "contradicciones_aplicadas": contradictions_applied,
        "fuentes_totales": total, "fuentes_alineadas": len(alineadas),
        "fuentes_descartadas": total - len(alineadas),
        "dominios_independientes": len(domains),
    }
