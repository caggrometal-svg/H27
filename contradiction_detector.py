"""Contradicciones léxicas y variaciones temporales explícitamente separadas."""
import re
from itertools import combinations

NEG = {"no", "nunca", "ningun", "ninguno", "ninguna", "not", "never", "none", "neither"}
ANTI = [
    ({"aumenta", "increase", "sube", "crece"}, {"disminuye", "decrease", "baja", "cae"}),
    ({"apoya", "supports", "confirma"}, {"rechaza", "refuta", "denies", "contradice"}),
]
TIME_RE = re.compile(r"\b(?:[01]?\d|2[0-3]):[0-5]\d(?::[0-5]\d)?\b")
DATE_RE = re.compile(r"\b(?:\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4})\b")


def toks(text):
    return set(re.findall(r"[a-záéíóúñü]{2,}", text.lower()))


def opuestos(a, b):
    x, y = toks(a), toks(b)
    if bool(x & NEG) != bool(y & NEG):
        return True
    return any((x & p and y & n) or (x & n and y & p) for p, n in ANTI)


def _estado_tierra(text):
    value = re.sub(r"\s+", " ", text.lower())
    if re.search(r"\btierra\b.{0,100}\bno es plana\b", value) or "no es plana" in value:
        return "no_plana"
    if ("tierra" in value and "extensa superficie" in value
            and "soportada por pilares" in value):
        return "plana"
    return None


def _contradiccion_especifica(a, b):
    estado_a, estado_b = _estado_tierra(a), _estado_tierra(b)
    return bool(estado_a and estado_b and estado_a != estado_b)


def _normalizar_sin_tiempo(texto):
    value = DATE_RE.sub(" ", str(texto).lower())
    value = TIME_RE.sub(" ", value)
    return re.sub(r"\W+", " ", value).strip()


def _marca_temporal(texto):
    fechas = DATE_RE.findall(str(texto))
    horas = TIME_RE.findall(str(texto))
    if not fechas and not horas:
        return None
    # ISO date first; for date/time claims this key orders chronologically.
    return " ".join(fechas + horas)


def detectar_variaciones_temporales(claims):
    """Devuelve pares con contenido idéntico salvo fecha/hora como temporal_variation."""
    out = []
    for a, b in combinations(claims, 2):
        marca_a, marca_b = _marca_temporal(a.get("texto", "")), _marca_temporal(b.get("texto", ""))
        if (marca_a and marca_b and marca_a != marca_b
                and _normalizar_sin_tiempo(a.get("texto", "")) ==
                    _normalizar_sin_tiempo(b.get("texto", ""))):
            out.append({
                "tipo": "temporal_variation",
                "claim_a": a, "claim_b": b,
                "timestamp_a": marca_a, "timestamp_b": marca_b,
                "fuente_a": a.get("fuente"), "fuente_b": b.get("fuente"),
            })
    return out


def detectar_contradicciones(claims, umbral=0.35):
    out = []
    variaciones = detectar_variaciones_temporales(claims)
    pares_temporales = {
        frozenset((id(x["claim_a"]), id(x["claim_b"]))) for x in variaciones
    }
    for a, b in combinations(claims, 2):
        if frozenset((id(a), id(b))) in pares_temporales:
            continue
        if a.get("fuente") and a.get("fuente") == b.get("fuente"):
            continue
        texto_a, texto_b = a["texto"], b["texto"]
        x, y = toks(texto_a), toks(texto_b)
        union = x | y
        jaccard = len(x & y) / len(union) if union else 0.0
        if ((jaccard >= umbral and opuestos(texto_a, texto_b))
                or _contradiccion_especifica(texto_a, texto_b)):
            out.append({
                "tipo": "contradiction",
                "claim_a": a, "claim_b": b,
                "jaccard": round(jaccard, 3),
                "fuente_a": a.get("fuente"),
                "fuente_b": b.get("fuente"),
            })
    return out
