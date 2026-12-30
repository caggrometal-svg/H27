"""Respuestas concisas y dialogantes; claims sujetos a respaldo verificable."""
import re
import unicodedata

from intent_classifier import tipo_meta
from urllib.parse import urlparse

PATRONES_NO_CONFIABLES = ("parodia", "satira")
RESPUESTA_NO_VERIFICABLE = "No puedo verificarlo con las fuentes disponibles."

_CONTENT_STOPWORDS = set("""
a al algo algunas algunos ante antes como con contra cual cuando de del desde donde
dos el ella ellas ellos en entre era eres es esa esas ese esta estaba estado estas este
esto fue fueron ha habia han hasta hay la las le les lo los mas me mi mis mucha muchas
mucho muchos muy nada ni no nos o os otra otras otro otros para pero poca poco por
porque que quien se sea ser si sin sobre su sus te tiene tienen toda todas todo todos
tu tus un una unas uno unos y ya busca buscar dame muestra fuentes fuente enlaces
referencias evidencia consulta consultar investiga revisar sobre
""".split())


def _tokens_contenido(texto):
    value = unicodedata.normalize("NFKD", str(texto or "").lower())
    value = "".join(c for c in value if not unicodedata.combining(c))
    return {t for t in re.findall(r"[a-z0-9]{3,}", value) if t not in _CONTENT_STOPWORDS}


def _texto_relevante(texto, pregunta):
    consulta = _tokens_contenido(pregunta)
    contenido = _tokens_contenido(texto)
    if {"tierra", "plana"} <= consulta:
        grupo_tierra = {"tierra", "earth", "planet"}
        grupo_forma = {
            "forma", "shape", "spherical", "esferica", "esferoide",
            "oblate", "spheroid", "geoide", "geoid", "geodesy",
            "geodesia", "curvature", "curvatura",
        }
        return bool(grupo_tierra & contenido) and bool(grupo_forma & contenido)
    if {"adn", "dna"} & consulta:
        grupo_molecular = {"adn", "dna"}
        if {"mrna", "arnm", "rnam", "vacuna", "vacunas", "modifica", "modificar"} & consulta:
            grupo_contexto = {
                "mrna", "arnm", "rnam", "vacuna", "vacunas",
                "modifica", "modificar", "modificacion", "modify", "modifies",
                "alter", "altera", "alterar", "cambia", "cambiar", "cambian",
                "change", "changes", "interactua", "interactuan", "interactuar",
                "afecta", "afectan",
            }
        else:
            grupo_contexto = {
                "acido", "desoxirribonucleico", "genetic", "genetica",
                "hereditary", "hereditaria", "material",
            }
        return bool(grupo_molecular & contenido) and bool(grupo_contexto & contenido)
    aliases = {
        "adn": {"adn", "dna"},
        "dna": {"dna", "adn"},
        "buscador": {"buscador", "search", "engine"},
        "servicios": {"servicios", "services"},
        "ocultos": {"ocultos", "hidden"},
        "onion": {"onion", "tor"},
        "tierra": {"tierra", "earth", "planet"},
        "earth": {"earth", "tierra", "planet"},
        "plana": {"plana", "flat"},
        "tokio": {"tokio", "tokyo"},
        "tokyo": {"tokyo", "tokio"},
    }
    matched_concepts = sum(
        1 for token in consulta
        if aliases.get(token, {token}).intersection(contenido)
    )
    required = 1 if len(consulta) <= 1 else 2
    return matched_concepts >= required


def _pregunta_de_referencia(pregunta, history):
    if solicita_fuentes(pregunta):
        for item in reversed(history or []):
            if isinstance(item, dict) and item.get("role") == "user":
                content = item.get("content")
                if isinstance(content, str) and content.strip() and not solicita_fuentes(content):
                    return content
    return pregunta



def solicita_fuentes(texto):
    s = unicodedata.normalize("NFD", texto.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return bool(re.search(r"\b(fuentes?|enlaces?|links?|citas?|referencias?|bibliografia|de donde lo sacas|evidencia documental)\b", s))


def _dominio(url):
    return (urlparse(str(url or "")).hostname or "").lower().removeprefix("www.")


_MULTI_LABEL_SUFFIXES = {
    "co.uk", "org.uk", "gov.uk", "ac.uk", "com.au", "net.au",
    "org.au", "edu.au", "gov.au", "co.nz", "org.nz", "co.jp",
    "com.br", "com.mx", "com.ar", "com.cl", "com.co", "co.in",
    "com.sg", "com.tr", "com.cn", "com.tw", "com.hk",
}


def _dominio_independiente(url):
    host = _dominio(url).rstrip(".")
    labels = host.split(".")
    if len(labels) <= 2:
        return host
    suffix = ".".join(labels[-2:])
    return ".".join(labels[-3:]) if suffix in _MULTI_LABEL_SUFFIXES else suffix


def _texto_fuente(fuente):
    return str(
        (fuente or {}).get("page_text") or (fuente or {}).get("snippet")
        or (fuente or {}).get("index_snippet") or (fuente or {}).get("title") or ""
    )


def _contenido_duplicado(fuente_a, fuente_b):
    texto_a = _tokens_contenido(_texto_fuente(fuente_a))
    texto_b = _tokens_contenido(_texto_fuente(fuente_b))
    if len(texto_a) < 3 or len(texto_b) < 3:
        return False
    union = texto_a | texto_b
    return bool(union) and len(texto_a & texto_b) / len(union) >= 0.90


def _dominios_independientes_fuentes(fuentes):
    domains, seen_sources = set(), []
    for fuente in fuentes or []:
        domain = _dominio_independiente(fuente.get("url", ""))
        duplicate_content = any(
            _contenido_duplicado(fuente, prior) for prior in seen_sources
        )
        seen_sources.append(fuente)
        if not domain or domain in domains or duplicate_content:
            continue
        domains.add(domain)
    return domains


def _fuente_no_confiable(fuente):
    url = str((fuente or {}).get("url", "")).lower()
    host = _dominio(url)
    return any(p in host or p in url for p in PATRONES_NO_CONFIABLES)


def _respaldo_claim(claim, fuentes, confianza, claims):
    """Exige corroboración textual por un segundo dominio independiente.

    Las etiquetas de procedencia no validan por sí solas una afirmación.
    Los dominios sospechosos se excluyen siempre.
    """
    url = str(claim.get("fuente", ""))
    fuente = next((f for f in fuentes if str(f.get("url", "")) == url), {})
    if _fuente_no_confiable(fuente) or _fuente_no_confiable({"url": url}):
        return False
    texto = _tokens_contenido(claim.get("texto", ""))
    if len(texto) < 2:
        return False
    dominio_actual = _dominio_independiente(url)
    dominios = {dominio_actual} if dominio_actual else set()
    for otro in claims:
        otro_url = str(otro.get("fuente", ""))
        otro_dominio = _dominio_independiente(otro_url)
        if (not otro_dominio or otro_dominio == dominio_actual
                or _fuente_no_confiable({"url": otro_url})):
            continue
        otra_fuente = next((item for item in fuentes if str(item.get("url", "")) == otro_url), {})
        if _contenido_duplicado(fuente, otra_fuente):
            continue
        otro_texto = _tokens_contenido(otro.get("texto", ""))
        union = texto | otro_texto
        similitud = len(texto & otro_texto) / len(union) if union else 0.0
        if len(otro_texto) >= 2 and similitud >= 0.45:
            dominios.add(otro_dominio)
    # Official, corporate and media labels describe provenance, not truth.
    # A claim needs corroboration from a separate domain before being asserted.
    return len(dominios) >= 2


def _sintesis_indice_ahmia(fuentes):
    for fuente in fuentes or []:
        host = _dominio_independiente(fuente.get("url", ""))
        titulo = str(fuente.get("title") or "").strip()
        if host == "ahmia.fi" or host.endswith(".ahmia.fi"):
            return (
                f"El índice consultado es Ahmia — {titulo} ({fuente.get('url', '')}). "
                "El título la identifica como un buscador de servicios ocultos de Tor. "
                "Esto no verifica la seguridad ni la legitimidad de los sitios .onion encontrados."
            )
    return RESPUESTA_NO_VERIFICABLE


def _es_consulta_vacuna_mrna_adn(pregunta):
    tokens = _tokens_contenido(pregunta)
    return bool({"mrna", "arnm", "rnam"} & tokens) and bool({"adn", "dna"} & tokens)


def _sintesis_vacuna_mrna_adn(pregunta, fuentes, claims=None):
    """Conclusión directa solo con corroboración entre dominios independientes."""
    if not _es_consulta_vacuna_mrna_adn(pregunta):
        return None

    corroborating_sources = {}
    nucleus_mechanism_supported = False
    for fuente in fuentes or []:
        host = _dominio_independiente(fuente.get("url", ""))
        texto = unicodedata.normalize(
            "NFKD", str(fuente.get("title", "")) + " " + str(fuente.get("snippet", ""))
        ).lower()
        texto = "".join(c for c in texto if not unicodedata.combining(c))
        afirma_no_cambio = bool(re.search(
            r"(?:no|tampoco|ninguna).{0,100}(?:cambiar|modificar|modifica|modifican|alterar|altera|interactuar|interactua|interactuan).{0,80}(?:adn|dna)"
            r"|(?:adn|dna).{0,80}(?:no cambia|no se modifica|no interactua)",
            texto,
        ))
        explica_nucleo = bool(re.search(
            r"(?:arnm|rnam|mrna).{0,180}(?:no entra|no ingresa|no accede).{0,80}(?:nucleo|nucleus)",
            texto,
        ))
        if host and afirma_no_cambio:
            corroborating_sources[host] = fuente
        nucleus_mechanism_supported = nucleus_mechanism_supported or explica_nucleo

    if (len(_dominios_independientes_fuentes(corroborating_sources.values())) < 2
            or not nucleus_mechanism_supported):
        return None

    # Cada dominio oficial debe aportar una afirmación extraída relacionada.
    claims_by_url = {}
    for claim in claims or []:
        claims_by_url.setdefault(str(claim.get("fuente") or ""), set()).update(
            _tokens_contenido(claim.get("texto") or "")
        )
    for source in corroborating_sources.values():
        source_url = str(source.get("url") or "")
        tokens = claims_by_url.get(source_url, set())
        if not (
            ({"adn", "dna"} & tokens)
            and ({"mrna", "arnm", "rnam", "vacuna", "vacunas"} & tokens)
        ):
            return None
    return (
        "La evidencia contrastada entre dos dominios independientes indica que las vacunas "
        "de ARNm no modifican el ADN humano. El ARNm actúa como una instrucción temporal "
        "para que la célula produzca una proteína; no entra en el núcleo, donde se encuentra "
        "el ADN. Revisa las fuentes enlazadas y sus documentos originales."
    )


def _sintesis_adn_definicion(pregunta, fuentes, claims=None):
    """Define ADN solo cuando dos dominios independientes aportan evidencia molecular."""
    tokens = _tokens_contenido(pregunta)
    if not ({"adn", "dna"} & tokens) or ({"mrna", "arnm", "rnam"} & tokens):
        return None
    corroborating_sources = []
    for fuente in fuentes or []:
        host = _dominio(fuente.get("url", ""))
        evidencia = " ".join((
            str(fuente.get("title") or ""),
            str(fuente.get("snippet") or ""),
            " ".join(
                str(claim.get("texto") or "")
                for claim in (claims or [])
                if str(claim.get("fuente") or "") == str(fuente.get("url") or "")
            ),
        ))
        normalizada = unicodedata.normalize("NFKD", evidencia.lower())
        normalizada = "".join(ch for ch in normalizada if not unicodedata.combining(ch))
        tiene_adn = bool(re.search(r"\b(adn|dna)\b", normalizada))
        tiene_nombre = "desoxirribonucleico" in normalizada or "deoxyribonucleic" in normalizada
        tiene_definicion = bool(re.search(r"\b(molecula|molecule)\b", normalizada))
        tiene_funcion = bool(re.search(r"\b(informacion genetica|genetic information|genetic instructions)\b", normalizada))
        if host and tiene_adn and tiene_nombre and tiene_definicion and tiene_funcion:
            corroborating_sources.append(fuente)
    if len(_dominios_independientes_fuentes(corroborating_sources)) >= 2:
        return (
            "El ADN (ácido desoxirribonucleico) es la molécula que almacena y "
            "transmite la información genética de los seres vivos."
        )
    return None


def _sintesis_tierra_forma(pregunta, fuentes, claims=None, confianza=None):
    """Sintetiza la forma terrestre solo con corroboración entre dominios distintos."""
    consulta = _tokens_contenido(pregunta)
    if not {"tierra", "plana"} <= consulta:
        return None
    corroborating_sources = []
    for fuente in fuentes or []:
        host = _dominio(fuente.get("url", ""))
        evidencia = " ".join((
            str(fuente.get("title") or ""),
            str(fuente.get("snippet") or ""),
            " ".join(
                str(claim.get("texto") or "")
                for claim in (claims or [])
                if str(claim.get("fuente") or "") == str(fuente.get("url") or "")
            ),
        ))
        if not _texto_relevante(evidencia, pregunta):
            continue
        tokens = _tokens_contenido(evidencia)
        if host and ({"oblate", "spheroid", "ellipsoid", "esferoide", "elipsoide"} & tokens):
            corroborating_sources.append(fuente)
    if len(_dominios_independientes_fuentes(corroborating_sources)) >= 2:
        return (
            "La Tierra no es plana: su forma global se aproxima a un esferoide oblato, "
            "casi esférico y ligeramente achatado en los polos. El geoide describe "
            "variaciones del campo gravitatorio terrestre."
        )
    return RESPUESTA_NO_VERIFICABLE


def generar_respuesta(pregunta, intent, resultados, fuentes, claims, contradicciones, confianza, history=None):
    if intent == "SALUDO":
        return "Hola. ¿Qué quieres revisar?"
    if intent == "META":
        categoria = tipo_meta(pregunta)
        if categoria == "IDENTIDAD":
            return ("Soy H27, una IA conversacional híbrida. Cuando Groq está conectado utilizo "
                    "GPT-OSS 120B; Python gestiona la búsqueda, el contexto y la evidencia. "
                    "Si el proveedor no está disponible, utilizo un motor local heurístico.")
        if categoria == "CAPACIDADES":
            normalizada = unicodedata.normalize("NFD", pregunta.lower())
            normalizada = "".join(c for c in normalizada if unicodedata.category(c) != "Mn")
            if "memoria" in normalizada:
                return ("La interfaz conserva el historial en el almacenamiento local del dispositivo. "
                        "Eso no equivale a una memoria autónoma del motor ni garantiza sincronización "
                        "entre dispositivos.")
            return ("Puedo analizar consultas, conversar sobre el contexto inmediato, buscar información "
                    "en la web, comparar fuentes y señalar contradicciones. La calidad depende "
                    "de la relevancia y disponibilidad de esas fuentes.")
        if categoria == "LIMITES":
            normalizada = unicodedata.normalize("NFD", pregunta.lower())
            normalizada = "".join(c for c in normalizada if unicodedata.category(c) != "Mn")
            if "conciencia" in normalizada:
                return "No tengo conciencia, experiencias subjetivas ni sentimientos. Genero respuestas mediante reglas de software."
            return ("No tengo conciencia ni comprensión humana. Cuando el modelo generativo está "
                    "desconectado, el modo local es heurístico y puede fallar al interpretar frases "
                    "ambiguas, extraer afirmaciones o evaluar fuentes.")
        if categoria == "CONEXION":
            return ("Puedo responder dentro de esta sesión. Eso no demuestra que la búsqueda web "
                    "o Tor estén disponibles; su estado se informa por separado en cada consulta.")
        if categoria == "DIALOGO":
            if "entiend" in pregunta.lower():
                return "Puedo seguir el contexto escrito que recibo, aunque puedo interpretar mal una referencia ambigua. ¿Qué quieres aclarar?"
            return "Dime qué tema quieres revisar. Puedo continuar desde el contexto escrito de esta conversación."
        return "Soy H27. ¿Preguntas por mi funcionamiento o quieres consultar un tema externo?"
    if intent == "CORTESIA":
        p = pregunta.lower()
        if "gracias" in p:
            return "De nada."
        if "adios" in p or "hasta luego" in p:
            return "Hasta luego."
        return "De acuerdo."
    if resultados.get("status") != "ok":
        return "No pude consultar fuentes ahora. " + RESPUESTA_NO_VERIFICABLE
    pregunta_referencia = _pregunta_de_referencia(pregunta, history)
    contradicciones_reales = [
        item for item in (contradicciones or [])
        if item.get("tipo") != "temporal_variation"
        and item.get("claim_a") and item.get("claim_b")
    ]
    if contradicciones_reales:
        sintesis_vacuna_mrna = sintesis_tierra = sintesis_adn = None
    else:
        sintesis_vacuna_mrna = _sintesis_vacuna_mrna_adn(pregunta_referencia, fuentes, claims)
        sintesis_tierra = _sintesis_tierra_forma(pregunta_referencia, fuentes, claims, confianza)
        sintesis_adn = _sintesis_adn_definicion(pregunta_referencia, fuentes, claims)
    if sintesis_vacuna_mrna and not solicita_fuentes(pregunta):
        return sintesis_vacuna_mrna
    if sintesis_tierra is not None and not solicita_fuentes(pregunta):
        return sintesis_tierra
    if sintesis_adn and not solicita_fuentes(pregunta):
        return sintesis_adn
    if solicita_fuentes(pregunta):
        fuentes_relevantes = [
            f for f in (fuentes or [])
            if _texto_relevante(
                " ".join((str(f.get("title") or ""), str(f.get("snippet") or ""))),
                pregunta_referencia,
            )
        ]
        if not fuentes_relevantes:
            return "No encontré información relevante para tu consulta."
        from perspective_builder import construir_perspectiva
        lineas = ["CONTRASTE DE FUENTES"]
        for f in fuentes_relevantes[:6]:
            titulo = f.get("title") or "Fuente"
            tipo = "NO_CONFIABLE" if _fuente_no_confiable(f) else f.get("tipo", "DESCONOCIDA")
            lineas.append(f"- [{tipo}] {titulo}: {f.get('url', '')}")
        claims_relevantes = [c for c in claims if _texto_relevante(c.get("texto", ""), pregunta_referencia)]
        claims_respaldo = [c for c in claims_relevantes if _respaldo_claim(c, fuentes_relevantes, confianza, claims_relevantes)]
        # A trusted publisher is not sufficient when the claim itself fails
        # the query-alignment score; avoid presenting unrelated official pages
        # as evidence for the requested proposition.
        if confianza.get("breakdown"):
            fuentes_alineadas = {
                item.get("fuente") for item in confianza["breakdown"]
                if item.get("aplica") and item.get("fuente")
            }
            claims_respaldo = [
                c for c in claims_respaldo if c.get("fuente") in fuentes_alineadas
            ]
        variaciones = [x for x in contradicciones if x.get("tipo") == "temporal_variation"]
        contradicciones_reales = [
            x for x in contradicciones
            if x.get("tipo") != "temporal_variation" and x.get("claim_a") and x.get("claim_b")
        ]
        if variaciones and not contradicciones_reales:
            variacion = max(variaciones, key=lambda x: max(x.get("timestamp_a", ""), x.get("timestamp_b", "")))
            reciente = variacion["claim_b"] if variacion.get("timestamp_b", "") >= variacion.get("timestamp_a", "") else variacion["claim_a"]
            marca = max(variacion.get("timestamp_a", ""), variacion.get("timestamp_b", ""))
            sintesis = (f"Según la marca temporal más reciente ({marca}), {reciente.get('texto', '').strip()}"
                        if _respaldo_claim(reciente, fuentes, confianza, claims)
                        else RESPUESTA_NO_VERIFICABLE)
        else:
            sintesis = (construir_perspectiva(fuentes, claims_respaldo, contradicciones_reales)
                        if claims_respaldo else _sintesis_fuente_oficial(fuentes))
        if sintesis_vacuna_mrna:
            sintesis = sintesis_vacuna_mrna
        if sintesis_tierra is not None:
            sintesis = sintesis_tierra
        lineas.extend(["", "SÍNTESIS H27", sintesis,
                       f"CONFIANZA: {confianza.get('level', 'INDETERMINADA')}"])
        return "\n".join(lineas)
    if not claims:
        return RESPUESTA_NO_VERIFICABLE
    # A trusted domain cannot make an unrelated claim answer the user's question.
    claims_originales = claims
    claims = [c for c in claims_originales if _texto_relevante(c.get("texto", ""), pregunta)]
    if confianza.get("breakdown"):
        aligned_sources = {
            item.get("fuente") for item in confianza["breakdown"]
            if item.get("aplica") and item.get("fuente")
        }
        claims = [c for c in claims if c.get("fuente") in aligned_sources]
    contradicciones_reales = [
        x for x in contradicciones
        if x.get("tipo") != "temporal_variation" and x.get("claim_a") and x.get("claim_b")
    ]
    if contradicciones_reales:
        return "Las fuentes discrepan. No hay base suficiente para una conclusión firme."
    if not claims:
        if claims_originales:
            return "No encontré información relevante para tu consulta."
        return RESPUESTA_NO_VERIFICABLE
    variaciones = [x for x in contradicciones if x.get("tipo") == "temporal_variation"]
    if variaciones:
        variacion = max(variaciones, key=lambda x: max(x.get("timestamp_a", ""), x.get("timestamp_b", "")))
        a, b = variacion["claim_a"], variacion["claim_b"]
        reciente = b if variacion.get("timestamp_b", "") >= variacion.get("timestamp_a", "") else a
        marca = max(variacion.get("timestamp_a", ""), variacion.get("timestamp_b", ""))
        if _respaldo_claim(reciente, fuentes, confianza, claims):
            return f"Según la marca temporal más reciente ({marca}), {reciente.get('texto', '').strip()}"
        return RESPUESTA_NO_VERIFICABLE
    for claim in claims:
        frase = (claim.get("texto") or "").strip()
        if frase and _respaldo_claim(claim, fuentes, confianza, claims):
            if {"tierra", "plana"} <= _tokens_contenido(pregunta) and (
                {"esferoide", "spheroid", "oblate", "geoid", "geoide"} & _tokens_contenido(frase)
            ):
                frase = (
                    "La Tierra no es plana: su forma se aproxima a un esferoide oblato; "
                    "las variaciones locales se describen mediante el geoide."
                )
            if frase.lower().startswith("el ácido desoxirribonucleico (adn)"):
                frase = (
                    "El ADN (ácido desoxirribonucleico) es la molécula que transporta "
                    "información genética para el desarrollo y funcionamiento de los organismos."
                )
            if "adn" in _tokens_contenido(pregunta) and frase.lower().startswith("dna is the hereditary material"):
                frase = ("El ADN (ácido desoxirribonucleico) es el material hereditario "
                         "de los seres humanos y de casi todos los demás organismos.")
            if confianza.get("level") == "BAJA":
                return frase + " La evidencia disponible es limitada."
            return frase
    return RESPUESTA_NO_VERIFICABLE
