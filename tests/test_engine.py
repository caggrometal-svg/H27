import intent_classifier,query_builder,source_classifier,claim_extractor,contradiction_detector,confidence_scorer,response_generator

def test_intents():
 assert intent_classifier.classify_intent("Hola")=="SALUDO"
 assert intent_classifier.classify_intent("Who are you?")=="META"
 assert intent_classifier.classify_intent("¿Qué ocurrió?")=="CONSULTA"

def test_query():
 q=query_builder.construir_query("La ciencia oficial y los datos de Chile en 2026")
 assert "ciencia" in q and "2026" in q and "la" not in q.split()

def test_sources():
 assert source_classifier.clasificar_url("https://gob.cl/a")["tipo"]=="OFICIAL"
 assert source_classifier.clasificar_url("https://arxiv.org/abs/1")["peso"]==1.0
 assert source_classifier.clasificar_url("https://medium.com/a")["peso"]==.5

def test_claims_contradictions():
 a=claim_extractor.extraer_claims("La medida es eficaz para reducir el riesgo.","https://a.gov")
 b=claim_extractor.extraer_claims("La medida no es eficaz para reducir el riesgo.","https://b.com")
 assert contradiction_detector.detectar_contradicciones(a+b)

def test_confidence():
 result=confidence_scorer.puntuar_confianza([],[],[])
 assert result["score"]==.25 and result["level"]=="BAJA" and result["breakdown"]==[]

def test_fixed_response():
 r=response_generator.generar_respuesta("x","CONSULTA",{"status":"unavailable"},[],[],[],{"level":"ALTA","score":.9})
 for h in ("HECHOS VERIFICABLES","INTERPRETACIÓN","ESPECULACIÓN","PERSPECTIVA H27","CONFIANZA","QUÉ FALTA"):assert h in r
 assert "No pude buscar en fuentes externas tras 2 intentos. Incertidumbre: ALTA." in r


def test_unknown_is_not_assumed_corporate():
 assert source_classifier.clasificar_url("https://unknown-example.invalid/post")["tipo"]=="DESCONOCIDA"
 assert source_classifier.clasificar_url("https://microsoft.com/about")["tipo"]=="CORPORATIVA"


def test_greeting_prefix_does_not_swallow_real_question():
 assert intent_classifier.classify_intent("Hola, qué pasó en las elecciones")=="CONSULTA"
 assert intent_classifier.classify_intent("Who are you and what happened today?")=="CONSULTA"


def test_earth_flat_claim_conflicts_with_geodetic_claim():
    claims = [
        {"texto": "La Tierra es una extensa superficie soportada por pilares rocosos.",
         "fuente": "https://example.net/flat"},
        {"texto": "La Tierra no es plana, sino un esferoide oblato.",
         "fuente": "https://example.org/science"},
    ]
    conflicts = contradiction_detector.detectar_contradicciones(claims)
    assert len(conflicts) == 1
    assert conflicts[0]["fuente_a"] != conflicts[0]["fuente_b"]


def test_official_and_alternative_sources_are_distinguished():
    official = source_classifier.clasificar_url("https://aegh.org/las-vacunas-de-arnm-no-cambian-el-adn/")
    alternative = source_classifier.clasificar_url("https://ifmnoticias.com/puede-una-vacuna-cambiar-el-genoma-humano/")
    assert official["tipo"] == "OFICIAL"
    assert alternative["tipo"] == "ALTERNATIVA"
    perspective = __import__("perspective_builder").construir_perspectiva(
        [official, alternative],
        [
            {"fuente": official["url"], "texto": "Las vacunas de ARNm no cambian el ADN."},
            {"fuente": alternative["url"], "texto": "Posiciones encontradas sobre vacunas y genoma humano."},
        ],
        [],
    )
    assert "fuente OFICIAL" in perspective
    assert "fuente ALTERNATIVA" in perspective


def test_claims_from_same_source_are_not_cross_source_contradictions():
    claims = [
        {"texto": "La Tierra es redonda, no es plana.", "fuente": "https://example.org/article"},
        {"texto": "Entonces, ¿la Tierra es redonda o plana?", "fuente": "https://example.org/article"},
    ]
    assert contradiction_detector.detectar_contradicciones(claims) == []
