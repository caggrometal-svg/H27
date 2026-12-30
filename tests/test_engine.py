import intent_classifier, query_builder, source_classifier, claim_extractor, contradiction_detector, confidence_scorer, response_generator

def test_intents():
    assert intent_classifier.classify_intent("Hola") == "SALUDO"
    assert intent_classifier.classify_intent("H9la") == "SALUDO"
    assert intent_classifier.classify_intent("H9LA:GR") == "CONSULTA"
    assert intent_classifier.classify_intent("Who are you?") == "META"
    assert intent_classifier.classify_intent("¿Qué ocurrió?") == "CONSULTA"
    assert intent_classifier.classify_intent("¿Estás online?") == "META"
    assert intent_classifier.classify_intent("¿Me entiendes?") == "META"
    assert intent_classifier.classify_intent("Hola, qué pasó en las elecciones") == "CONSULTA"
    assert intent_classifier.classify_intent("Gracias") == "CORTESIA"

def test_query():
    q = query_builder.construir_query("La ciencia oficial y los datos de Chile en 2026")
    assert "ciencia" in q and "2026" in q and "la" not in q.split()

def test_sources():
    assert source_classifier.clasificar_url("https://gob.cl/a")["tipo"] == "OFICIAL"
    assert source_classifier.clasificar_url("https://arxiv.org/abs/1")["peso"] == .5
    assert source_classifier.clasificar_url("https://medium.com/a")["peso"] == .5

def test_claims_contradictions():
    a = claim_extractor.extraer_claims("La medida es eficaz para reducir el riesgo.", "https://a.gov")
    b = claim_extractor.extraer_claims("La medida no es eficaz para reducir el riesgo.", "https://b.com")
    assert contradiction_detector.detectar_contradicciones(a + b)

def test_confidence():
    result = confidence_scorer.puntuar_confianza([], [], [])
    assert result["score"] == 0.0 and result["level"] == "BAJA" and result["breakdown"] == []

def test_conversational_response_is_short_and_has_no_sources():
    answer = response_generator.generar_respuesta("Hola", "SALUDO", {}, [], [], [], {})
    assert "Hola." in answer
    assert "HECHOS VERIFICABLES" not in answer
    assert "http" not in answer

def test_online_is_meta_not_lexical_search():
    answer = response_generator.generar_respuesta("¿Estás online?", "META", {}, [], [], [], {})
    assert "sesión" in answer and "búsqueda web" in answer
    assert "Cambridge" not in answer
    assert "HECHOS VERIFICABLES" not in answer

def test_sources_are_only_shown_when_requested():
    assert response_generator.solicita_fuentes("¿De dónde lo sacas?")
    assert response_generator.solicita_fuentes("Dame los enlaces")
    assert not response_generator.solicita_fuentes("¿Qué ocurrió?")

def test_unknown_is_not_assumed_corporate():
    assert source_classifier.clasificar_url("https://unknown-example.invalid/post")["tipo"] == "DESCONOCIDA"
    assert source_classifier.clasificar_url("https://microsoft.com/about")["tipo"] == "CORPORATIVA"

def test_official_and_alternative_source_labels():
    official = source_classifier.clasificar_url("https://aegh.org/las-vacunas-de-arnm-no-cambian-el-adn/")
    alternative = source_classifier.clasificar_url("https://ifmnoticias.com/puede-una-vacuna-cambiar-el-genoma-humano/")
    assert official["tipo"] == "OFICIAL"
    assert alternative["tipo"] == "ALTERNATIVA"

def test_claims_from_same_source_are_not_cross_source_contradictions():
    claims = [
        {"texto": "La Tierra es redonda, no es plana.", "fuente": "https://example.org/article"},
        {"texto": "Entonces, ¿la Tierra es redonda o plana?", "fuente": "https://example.org/article"},
    ]
    assert contradiction_detector.detectar_contradicciones(claims) == []



def test_ahmia_is_classified_as_an_index_not_an_authority():
    assert source_classifier.clasificar_url("https://ahmia.fi/about/")["tipo"] == "INDICE"
    assert source_classifier.clasificar_url("https://example.onion/")["tipo"] == "DESCONOCIDA"


def test_chat_exposes_onion_sources_even_after_eight_conventional_sources(monkeypatch):
    import asyncio
    from fastapi.testclient import TestClient
    import main

    class FakeRedis:
        async def eval(self, script, numkeys, key, ttl):
            return 1

    async def fake_search(_query):
        rows = [{
            "title": f"Conventional source {index}",
            "url": f"https://source{index}.example.org/article",
            "snippet": "security information and research",
        } for index in range(10)]
        rows.append({
            "title": "Hidden security service",
            "url": "http://securitytest123.onion/",
            "snippet": "security service information",
        })
        return {
            "status": "ok",
            "provider": "Bing RSS",
            "results": rows,
            "tor_status": "ok",
            "tor_error": None,
        }

    monkeypatch.setattr(main, "redis_client", FakeRedis())
    monkeypatch.setattr(main, "classify_intent", lambda _message: "CONSULTA")
    monkeypatch.setattr(main, "buscar", fake_search)
    async def fake_enrich(rows, limit=4):
        return rows
    monkeypatch.setattr(main, "enrich_all_pages", fake_enrich)
    monkeypatch.setattr(main, "generar_respuesta", lambda *args, **kwargs: "ok")
    monkeypatch.setattr(main, "puntuar_confianza", lambda *args, **kwargs: {"level": "MEDIA"})

    client = TestClient(main.app)
    response = client.post("/chat", json={"message": "Busca servicios de seguridad informática"})
    assert response.status_code == 200
    urls = [source["url"] for source in response.json()["source_links"]]
    assert "http://securitytest123.onion/" in urls


def test_chat_always_returns_numeric_confidence(monkeypatch):
    from fastapi.testclient import TestClient
    import main

    class FakeRedis:
        async def eval(self, script, numkeys, key, ttl):
            return 1

    monkeypatch.setattr(main, "redis_client", FakeRedis())
    response = TestClient(main.app).post("/chat", json={"message": "Hola"})
    assert response.status_code == 200
    confidence = response.json()["confidence"]
    assert isinstance(confidence, (int, float))
    assert 0.0 <= confidence <= 1.0
    assert response.json()["confidence_details"]["score"] == confidence



def test_meta_confidence_is_fixed_and_ignores_sources():
    source = {"url": "https://example.org", "title": "Relevant", "snippet": "Relevant"}
    result = confidence_scorer.puntuar_confianza([], [source], [], intent="META")
    assert result["score"] == 0.5
    assert result["intent"] == "META"
    assert result["breakdown"] == []


def test_factual_confidence_requires_extracted_aligned_claims():
    sources = [
        {"url": "https://a.example/a", "title": "La Tierra es plana, medición A",
         "snippet": "La Tierra es plana según el registro de observación geográfica A con método propio.", "peso": 1.0},
        {"url": "https://b.example/b", "title": "La Tierra es plana, estudio B",
         "snippet": "El estudio B sostiene que la Tierra es plana tras analizar sus mediciones y registros.", "peso": 1.0},
        {"url": "https://c.example/c", "title": "La Tierra es plana, informe C",
         "snippet": "El informe C afirma que la Tierra es plana con un conjunto de datos diferente.", "peso": 1.0},
    ]
    unverified = confidence_scorer.puntuar_confianza(
        [], sources, [], claim_principal="la tierra es plana", intent="FACTUAL"
    )
    assert unverified["score"] == 0.0
    claims = [
        {"texto": "La Tierra es plana", "fuente": item["url"]}
        for item in sources
    ]
    verified = confidence_scorer.puntuar_confianza(
        claims, sources, [], claim_principal="la tierra es plana", intent="FACTUAL"
    )
    assert verified["score"] == 1.0
    assert verified["agreement"] == 1.0
    assert verified["independence"] == 1.0



def test_chat_meta_intents_return_fixed_meta_confidence(monkeypatch):
    from fastapi.testclient import TestClient
    import main

    class FakeRedis:
        async def eval(self, script, numkeys, key, ttl):
            return 1

    monkeypatch.setattr(main, "redis_client", FakeRedis())
    client = TestClient(main.app)
    for message in ("hola", "quién eres"):
        response = client.post("/chat", json={"message": message})
        assert response.status_code == 200
        data = response.json()
        assert data["confidence"] == 0.5
        assert data["confidence_details"]["intent"] == "META"



def test_mrna_dna_query_without_extracted_claims_is_not_verified():
    sources = [
        {"url": "https://www.cdc.gov/example", "tipo": "OFICIAL",
         "title": "mRNA vaccines do not change DNA", "snippet": "mRNA does not alter DNA"},
        {"url": "https://vaccination-info.europa.eu/example", "tipo": "OFICIAL",
         "title": "mRNA does not enter nucleus", "snippet": "mRNA does not enter the nucleus"},
    ]
    answer = response_generator.generar_respuesta(
        "la vacuna mRNA modifica el ADN humano", "CONSULTA",
        {"status": "ok"}, sources, [], [], {"score": 0.0, "level": "BAJA"}
    )
    assert answer == "No puedo verificarlo con las fuentes disponibles."


def test_earth_shape_query_without_extracted_claims_is_not_verified():
    sources = [{
        "url": "https://science.nasa.gov/earth/",
        "tipo": "OFICIAL",
        "title": "Earth shape oblate spheroid",
        "snippet": "Earth is an oblate spheroid.",
    }]
    answer = response_generator.generar_respuesta(
        "la tierra es plana", "CONSULTA", {"status": "ok"},
        sources, [], [], {"score": 0.0, "level": "BAJA"}
    )
    assert answer == "No puedo verificarlo con las fuentes disponibles."
