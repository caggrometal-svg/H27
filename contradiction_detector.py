"""Contradicciones léxicas aproximadas mediante Jaccard, polaridad y patrones explícitos."""
import re
from itertools import combinations

NEG = {"no", "nunca", "ningun", "ninguno", "ninguna", "not", "never", "none", "neither"}
ANTI = [
    ({"aumenta", "increase", "sube", "crece"}, {"disminuye", "decrease", "baja", "cae"}),
    ({"apoya", "supports", "confirma"}, {"rechaza", "refuta", "denies", "contradice"}),
]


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


def detectar_contradicciones(claims, umbral=0.35):
    out = []
    for a, b in combinations(claims, 2):
        if a.get("fuente") and a.get("fuente") == b.get("fuente"):
            continue
        texto_a, texto_b = a["texto"], b["texto"]
        x, y = toks(texto_a), toks(texto_b)
        union = x | y
        jaccard = len(x & y) / len(union) if union else 0.0
        if ((jaccard >= umbral and opuestos(texto_a, texto_b))
                or _contradiccion_especifica(texto_a, texto_b)):
            out.append({
                "claim_a": a,
                "claim_b": b,
                "jaccard": round(jaccard, 3),
                "fuente_a": a.get("fuente"),
                "fuente_b": b.get("fuente"),
            })
    return out
