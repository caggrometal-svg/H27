"""Clasificador de intención conversacional antes de cualquier búsqueda."""
import re
import unicodedata

SALUDOS = {"hola", "holi", "hi", "hello", "buenas", "buenos dias",
           "buenas tardes", "buenas noches", "hey", "que tal", "como estas"}
META = {
    "quien eres", "que haces", "como funcionas", "para que sirves",
    "estas online", "estas conectado", "estas conectada", "sigues ahi",
    "me entiendes", "funcionas", "estas disponible", "puedes hablar",
    "who are you", "what are you", "what do you do", "how do you work",
    "are you online", "are you there"
}
CORTESIA = {"gracias", "muchas gracias", "vale", "ok", "okay", "entiendo",
            "perfecto", "de acuerdo", "listo", "adios", "hasta luego"}

def _normalizar(texto):
    texto = unicodedata.normalize("NFD", texto.lower())
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9 ]", " ", texto)

def classify_intent(texto):
    t = re.sub(r"\s+", " ", _normalizar(texto)).strip()
    if t in SALUDOS:
        return "SALUDO"
    if t in META:
        return "META"
    if t in CORTESIA:
        return "CORTESIA"
    # Un saludo al inicio no debe ocultar una pregunta factual posterior.
    for saludo in sorted(SALUDOS, key=len, reverse=True):
        if t.startswith(saludo + " "):
            resto = t[len(saludo):].strip()
            if resto in META:
                return "META"
            if resto in CORTESIA:
                return "CORTESIA"
            return "CONSULTA"
    return "CONSULTA"
