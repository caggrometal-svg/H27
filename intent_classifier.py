"""Clasificador de intención: distingue diálogo sobre H27 de consultas temáticas."""
import re
import unicodedata

SALUDOS = {"hola", "holi", "hi", "hello", "buenas", "buenos dias",
           "buenas tardes", "buenas noches", "hey", "que tal", "como estas"}
CORTESIA = {"gracias", "muchas gracias", "vale", "ok", "okay", "entiendo",
            "perfecto", "de acuerdo", "listo", "adios", "hasta luego"}

# Patrones anclados: una mención a "tú" no basta para convertir una consulta
# temática en META. El patrón debe preguntar por la identidad/capacidad de H27.
_META_PATTERNS = {
    "IDENTIDAD": (
        r"^(?:quien eres(?: tu)?|que eres(?: tu)?|que es h27|quien es h27|"
        r"presentate|identificate|como te llamas|cual es tu nombre|"
        r"como te puedo llamar|tu nombre|nombre tienes|que nombre tienes|eres h27|eres una ia|eres humano|eres real|eres un robot|que modelo eres|quien te creo|quien desarrollo h27|who are you|what are you|"
        r"what is your name|whats your name|what s your name|introduce yourself|identify yourself)$",
    ),
    "CAPACIDADES": (
        r"^(?:que haces|para que sirves|como funcionas|que puedes hacer|"
        r"que sabes hacer|que eres capaz de hacer|cual es tu funcion|cual es tu proposito|cuales son tus capacidades|"
        r"que capacidades tienes|tus capacidades|cuales son tus cualidades|"
        r"que cualidades tienes|tus cualidades|que habilidades tienes|"
        r"tus habilidades|tus fortalezas|en que eres bueno|"
        r"what do you do|how do you work)$",
    ),
    "LIMITES": (
        r"^(?:cuales son tus limitaciones|que limitaciones tienes|"
        r"tus limitaciones|que no puedes hacer|que no sabes hacer|"
        r"cuales son tus limites|cuales son tus limitaciones|tienes conciencia|tienes memoria|"
        r"what are your limitations)$",
    ),
    "CONEXION": (
        r"^(?:estas online|estas conectado|estas conectada|sigues ahi|"
        r"estas disponible|puedes hablar|tienes internet|"
        r"tienes acceso a internet|estas conectado a internet|"
        r"are you online|are you there|are you connected|are you available|"
        r"can you talk)$",
    ),
    "DIALOGO": (
        r"^(?:me entiendes|puedes entenderme|recuerdas lo que dije|"
        r"puedes seguir el contexto|que sigue|qe sige|qe sigue|que sige|"
        r"ke sigue|y ahora|que hacemos ahora|continuamos|como seguimos)$",
    ),
}

def _normalizar(texto):
    texto = unicodedata.normalize("NFD", str(texto or "").lower())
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


def tipo_meta(texto):
    """Devuelve el subtipo META o None; no clasifica preguntas temáticas."""
    t = re.sub(r"\s+", " ", _normalizar(texto)).strip()
    for categoria, patrones in _META_PATTERNS.items():
        if any(re.fullmatch(patron, t) for patron in patrones):
            return categoria
    return None


def classify_intent(texto):
    t = re.sub(r"\s+", " ", _normalizar(texto)).strip()
    if t in SALUDOS:
        return "SALUDO"
    if tipo_meta(t):
        return "META"
    if t in CORTESIA:
        return "CORTESIA"
    # Tolera errores tipográficos solo en saludos/cortesías breves.
    if len(t.split()) == 1 and 3 <= len(t) <= 6:
        if any(_distancia_edicion_uno(t, saludo) for saludo in SALUDOS
               if " " not in saludo and 3 <= len(saludo) <= 6):
            return "SALUDO"
        if any(_distancia_edicion_uno(t, palabra) for palabra in ("gracias", "gracia", "vale", "listo")):
            return "CORTESIA"
    # Un saludo seguido de una pregunta temática no oculta esa consulta.
    for saludo in sorted(SALUDOS, key=len, reverse=True):
        if t.startswith(saludo + " "):
            resto = t[len(saludo):].strip()
            if tipo_meta(resto):
                return "META"
            if resto in CORTESIA:
                return "CORTESIA"
            return "CONSULTA"
    return "CONSULTA"
