"""Clasificador de intención conversacional antes de cualquier búsqueda."""
import re
import unicodedata

SALUDOS = {"hola", "holi", "hi", "hello", "buenas", "buenos dias",
           "buenas tardes", "buenas noches", "hey", "que tal", "como estas"}
META = {
    "quien eres", "que eres", "que haces", "como funcionas", "para que sirves",
    "identificate", "presentate", "introduce yourself", "identify yourself",
    "estas online", "estas conectado", "estas conectada", "sigues ahi",
    "que sigue", "qe sige", "qe sigue", "que sige", "ke sigue", "y ahora", "que hacemos ahora", "continuamos", "como seguimos",
    "me entiendes", "funcionas", "estas disponible", "puedes hablar",
    "tu nombre", "como te llamas", "cual es tu nombre", "como te puedo llamar",
    "quien eres tu", "eres h27", "nombre tienes",
    "tus cualidades", "cuales son tus cualidades", "que cualidades tienes",
    "tus capacidades", "que capacidades tienes", "que puedes hacer",
    "tus habilidades", "que habilidades tienes", "tus fortalezas",
    "tus limitaciones", "cuales son tus limitaciones", "en que eres bueno",
    "who are you", "what are you", "what do you do", "how do you work",
    "are you online", "are you there", "are you connected", "are you available",
    "can you talk", "what is your name", "what's your name"
}
CORTESIA = {"gracias", "muchas gracias", "vale", "ok", "okay", "entiendo",
            "perfecto", "de acuerdo", "listo", "adios", "hasta luego"}


def _normalizar(texto):
    texto = unicodedata.normalize("NFD", texto.lower())
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9 ]", " ", texto)


def _distancia_edicion_uno(a, b):
    """True si dos palabras difieren en una inserción, borrado o sustitución."""
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1:
        return False
    i = j = diferencias = 0
    while i < len(a) and j < len(b):
        if a[i] == b[j]:
            i += 1
            j += 1
            continue
        diferencias += 1
        if diferencias > 1:
            return False
        if len(a) > len(b):
            i += 1
        elif len(b) > len(a):
            j += 1
        else:
            i += 1
            j += 1
    if i < len(a) or j < len(b):
        diferencias += 1
    return diferencias <= 1


def classify_intent(texto):
    t = re.sub(r"\s+", " ", _normalizar(texto)).strip()
    if t in SALUDOS:
        return "SALUDO"
    if t in META:
        return "META"
    if t in CORTESIA:
        return "CORTESIA"
    # Reconoce preguntas directas sobre identidad aunque incluyan puntuación
    # o pequeñas variaciones de formulación.
    if t in {"tu nombre", "como te llamas", "cual es tu nombre",
             "como te puedo llamar", "quien eres tu", "eres h27"}:
        return "META"
    # Tolera un error tipográfico en mensajes breves de una sola palabra.
    # No se aplica a frases ni a tickers con separadores, como H9LA:GR.
    if len(t.split()) == 1 and 3 <= len(t) <= 6:
        if any(_distancia_edicion_uno(t, saludo) for saludo in SALUDOS
               if " " not in saludo and 3 <= len(saludo) <= 6):
            return "SALUDO"
        if any(_distancia_edicion_uno(t, palabra) for palabra in ("gracias", "gracia", "vale", "listo")):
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
