"""Scoring transparente con alineación léxica Jaccard; no confunde dominio con evidencia."""
import logging
import re

from query_builder import construir_query

UMBRAL_ALINEACION = 0.15
_LOG = logging.getLogger("h27.confidence")


def _terminos(texto):
    return set(construir_query(str(texto or ""), top_n=100).split())


def _jaccard(a, b):
    ta, tb = _terminos(a), _terminos(b)
    union = ta | tb
    return len(ta & tb) / len(union) if union else 0.0


def _entidad_ancla(principal, contenido):
    """Alinea por nombres propios explícitos aunque el título de la fuente sea breve."""
    nombres = []
    for token in str(principal or "").split():
        limpio = token.strip(".,:;!?()[]{}¿¡\"'“”")
        if len(limpio) >= 4 and limpio[:1].isupper():
            nombres.append(limpio.casefold())
    texto = str(contenido or "").casefold()
    return any(nombre in texto for nombre in nombres)


def puntuar_confianza(claims, fuentes, contradicciones, claim_principal=None):
    """Devuelve score, level y trazabilidad por cada fuente recuperada.

    El texto de cada fuente procede de su título/snippet y de los claims
    extraídos asociados a su URL. claim_principal debe ser la consulta original.
    """
    fuentes = list(fuentes or [])
    claims = list(claims or [])
    contradicciones = list(contradicciones or [])
    total = len(fuentes)
    if total == 0:
        return {
            "score": 0.25, "level": "BAJA", "breakdown": [],
            "contradicciones_aplicadas": 0, "fuentes_totales": 0,
            "fuentes_alineadas": 0, "fuentes_descartadas": 0,
        }

    principal = claim_principal or (claims[0].get("texto", "") if claims else "")
    claims_por_fuente = {}
    for claim in claims:
        url = claim.get("fuente")
        if url:
            claims_por_fuente.setdefault(url, []).append(str(claim.get("texto", "")))

    breakdown = []
    alineadas = []
    score = 0.5
    aportes_bajos = 0
    pesos_por_url = {f.get("url", ""): float(f.get("peso", 0.0) or 0.0) for f in fuentes}

    for fuente in fuentes:
        url = str(fuente.get("url", ""))
        tipo = str(fuente.get("tipo", "DESCONOCIDA"))
        peso = float(fuente.get("peso", 0.0) or 0.0)
        contenido = " ".join(
            [str(fuente.get("title", "")), str(fuente.get("snippet", ""))]
            + claims_por_fuente.get(url, [])
        )
        j = _jaccard(principal, contenido)
        alineada_lexica = j > UMBRAL_ALINEACION
        ancla_entidad = _entidad_ancla(principal, contenido)
        alineada = alineada_lexica or ancla_entidad
        aporte = 0.0
        if alineada:
            alineadas.append(fuente)
            if alineada_lexica:
                if peso > 0.7:
                    aporte = 0.15
                elif 0.5 <= peso <= 0.7:
                    aporte = 0.10
                elif 0.3 <= peso < 0.5 and aportes_bajos < 2:
                    aporte = 0.05
                    aportes_bajos += 1
                score += aporte
                razon = f"alineacion_lexica: jaccard {j:.3f} > {UMBRAL_ALINEACION}"
            else:
                razon = "entidad_ancla: coincidencia de nombre propio; sin aporte automático a confianza"
        else:
            razon = f"sin_alineacion: jaccard {j:.3f} < {UMBRAL_ALINEACION}"
        _LOG.debug("confidence source=%s weight=%.3f jaccard=%.6f aligned=%s contribution=%.3f", url, peso, j, alineada, aporte)
        breakdown.append({
            "fuente": url, "tipo": tipo, "peso": peso,
            "jaccard": round(j, 3), "aporte": round(aporte, 3),
            "aplica": aporte > 0.0, "razon": razon,
        })

    contradicciones_aplicadas = 0
    for contradiccion in contradicciones:
        if contradiccion.get("tipo") == "temporal_variation":
            continue
        urls = {
            contradiccion.get("fuente_a"),
            contradiccion.get("fuente_b"),
            (contradiccion.get("claim_a") or {}).get("fuente"),
            (contradiccion.get("claim_b") or {}).get("fuente"),
        }
        if any(pesos_por_url.get(url, 0.0) > 0.7 for url in urls if url):
            contradicciones_aplicadas += 1
    score -= 0.15 * contradicciones_aplicadas

    if not alineadas:
        score -= 0.25
    elif all(f.get("tipo", "DESCONOCIDA") in {"ALTERNATIVA", "DESCONOCIDA"} for f in alineadas):
        score -= 0.10

    score = max(0.0, min(1.0, score))
    level = "BAJA" if score < 0.35 else "MEDIA" if score <= 0.70 else "ALTA"
    return {
        "score": round(score, 2), "level": level, "breakdown": breakdown,
        "contradicciones_aplicadas": contradicciones_aplicadas,
        "fuentes_totales": total, "fuentes_alineadas": len(alineadas),
        "fuentes_descartadas": total - len(alineadas),
    }
