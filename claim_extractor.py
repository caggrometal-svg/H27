"""Extrae afirmaciones completas de snippets sin NLP pesado."""
import re
import unicodedata

HEDGES = (
    "podría", "podria", "según", "segun", "al parecer", "aparentemente",
    "posiblemente", "quizás", "quizas", "might", "could", "possibly",
    "apparently", "according to", "may",
)
_VERBS = {
    "es", "son", "fue", "fueron", "será", "sera", "son", "está", "esta",
    "están", "estan", "tiene", "tienen", "contiene", "contienen",
    "almacena", "almacenan", "transporta", "transportan", "produce",
    "producen", "causa", "causan", "reduce", "reducen", "evita", "evitan",
    "permite", "permiten", "modifica", "modifican", "altera", "alteran",
    "cambia", "cambian", "entra", "ingresa", "interactúa", "interactua",
    "interactúan", "interactuan", "puede", "pueden", "cambiar", "cambie",
    "modificar", "modifique", "afecta", "afectan", "utiliza", "utilizan",
    "is", "are", "was", "were", "has",
    "have", "contains", "contain", "stores", "store", "carries", "carry",
    "produces", "produce", "causes", "cause", "reduces", "prevents",
    "prevents", "does", "do", "changes", "change", "alters", "alter",
    "modifies", "modify", "enters", "enter", "interacts", "interact",
    "consists", "means", "represents", "describes", "described", "isn't", "doesn't",
}


def extraer_claims(snippet, fuente):
    """Descarta fragmentos de índices/índices PDF y conserva frases con predicado."""
    url = fuente.get("url", "") if isinstance(fuente, dict) else str(fuente)
    cleaned = unicodedata.normalize("NFKC", str(snippet or ""))
    cleaned = re.sub(r"(?m)^\s*[A-Za-z0-9_-]+_hero\s*$", "", cleaned)
    cleaned = re.sub(r"(?m)^\s*#{1,6}\s*.*$", "", cleaned)
    cleaned = re.sub(r"(?mi)^\s*(updated|research question):\s*.*$", "", cleaned)
    cleaned = re.sub(r"(?m)^\s*\d+\s*(?:©|$).*$", "", cleaned)
    cleaned = re.sub(r"\bPID_\d+\b", "", cleaned)
    cleaned = re.sub(r"\.{3,}", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    out = []
    for sentence in re.split(r"(?<=[.!?])\s+", cleaned):
        sentence = sentence.strip(" -•\t")
        if len(sentence) < 24 or re.search(r"©\s*FUOC|fundamentos de seguridad informática\s+\d", sentence, re.I):
            continue
        tokens = re.findall(r"[\wáéíóúñü-]+", sentence, re.I)
        if len(tokens) < 5:
            continue
        if not any(token.lower() in _VERBS for token in tokens[1:]):
            continue
        kind = "HEDGED" if any(h in sentence.lower() for h in HEDGES) else "ASSERTIVA"
        verb = next((token for token in tokens[1:] if token.lower() in _VERBS), "")
        out.append({
            "texto": sentence,
            "tipo": kind,
            "sujeto": tokens[0] if tokens else "",
            "verbo": verb,
            "objeto": " ".join(tokens[tokens.index(verb) + 1:]) if verb else " ".join(tokens[1:]),
            "fuente": url,
        })
    return out
