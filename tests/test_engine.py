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
 assert confidence_scorer.puntuar_confianza([],[],[])=={"valor":.3,"nivel":"BAJA"}

def test_fixed_response():
 r=response_generator.generar_respuesta("x","CONSULTA",{"status":"unavailable"},[],[],[],{"nivel":"ALTA","valor":.9})
 for h in ("HECHOS VERIFICABLES","INTERPRETACIÓN","ESPECULACIÓN","PERSPECTIVA H27","CONFIANZA","QUÉ FALTA"):assert h in r
 assert "No pude buscar. Incertidumbre ALTA." in r


def test_unknown_is_not_assumed_corporate():
 assert source_classifier.clasificar_url("https://unknown-example.invalid/post")["tipo"]=="DESCONOCIDA"
 assert source_classifier.clasificar_url("https://microsoft.com/about")["tipo"]=="CORPORATIVA"


def test_greeting_prefix_does_not_swallow_real_question():
 assert intent_classifier.classify_intent("Hola, qué pasó en las elecciones")=="CONSULTA"
 assert intent_classifier.classify_intent("Who are you and what happened today?")=="CONSULTA"
