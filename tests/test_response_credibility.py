import response_generator


def test_low_credibility_claim_is_not_presented():
    claim = {
        "texto": "La Oficina para Superficies No Esféricas reconoce una geografía alternativa.",
        "fuente": "https://sitio-desconocido.invalid/articulo",
    }
    answer = response_generator.generar_respuesta(
        "la tierra es plana",
        "CONSULTA",
        {"status": "ok"},
        [{"url": claim["fuente"], "tipo": "DESCONOCIDA", "peso": 0.3}],
        [claim],
        [],
        {"level": "BAJA"},
    )
    assert answer == "No encontré información relevante para tu consulta."


def test_suspicious_domain_is_never_accepted_as_backing():
    claim = {
        "texto": "Afirmación no respaldada que parece plausible para el lector.",
        "fuente": "https://conspiracy-example.invalid/post",
    }
    assert not response_generator._respaldo_claim(
        claim,
        [{"url": claim["fuente"], "tipo": "OFICIAL", "peso": 1.0}],
        {"level": "ALTA"},
        [claim],
    )


def test_corroboration_requires_two_independent_domains():
    claim = {"texto": "La afirmación tiene suficiente longitud para la prueba.", "fuente": "https://a.invalid/x"}
    duplicate = {"texto": claim["texto"], "fuente": "https://b.invalid/y"}
    assert response_generator._respaldo_claim(
        claim,
        [{"url": claim["fuente"], "tipo": "DESCONOCIDA"},
         {"url": duplicate["fuente"], "tipo": "ALTERNATIVA"}],
        {"level": "BAJA"},
        [claim, duplicate],
    )



def test_official_ahmia_source_gets_bounded_source_grounded_summary():
    answer = response_generator.generar_respuesta(
        "Busca fuentes verificables sobre Ahmia, el buscador de servicios onion",
        "CONSULTA",
        {"status": "ok"},
        [{"url": "https://ahmia.fi/", "title": "Ahmia — Search Tor Hidden Services",
          "tipo": "OFICIAL", "peso": 1.0}],
        [], [], {"level": "MEDIA"},
    )
    assert "Ahmia" in answer
    assert "buscador de servicios ocultos de Tor" in answer
    assert "no verifica la seguridad" in answer


def test_unrelated_result_is_not_returned_even_when_its_domain_is_official():
    claim = {
        "texto": "Hola VPN permite desbloquear sitios web.",
        "fuente": "https://hola.org/",
    }
    answer = response_generator.generar_respuesta(
        "Qe es el adn?",
        "CONSULTA",
        {"status": "ok"},
        [{"url": claim["fuente"], "tipo": "OFICIAL", "peso": 1.0,
          "title": "Hola VPN - Your Website Unblocker", "snippet": claim["texto"]}],
        [claim],
        [],
        {"level": "ALTA"},
    )
    assert answer == "No encontré información relevante para tu consulta."


def test_adn_claim_is_relevant_when_two_domains_corroborate_the_definition():
    url_a = "https://example.gov/adn"
    url_b = "https://independent-lab.org/dna"
    claim_a = {
        "texto": "El ácido desoxirribonucleico (ADN) es la molécula que almacena información genética.",
        "fuente": url_a,
    }
    claim_b = {
        "texto": "DNA (deoxyribonucleic acid) is the molecule that stores genetic information.",
        "fuente": url_b,
    }
    answer = response_generator.generar_respuesta(
        "Qe es el adn?",
        "CONSULTA",
        {"status": "ok"},
        [
            {"url": url_a, "tipo": "OFICIAL", "title": "Definición de ADN",
             "snippet": claim_a["texto"]},
            {"url": url_b, "tipo": "DESCONOCIDA", "title": "DNA definition",
             "snippet": claim_b["texto"]},
        ],
        [claim_a, claim_b],
        [],
        {"level": "MEDIA"},
    )
    assert answer.startswith("El ADN (ácido desoxirribonucleico)")


def test_source_request_uses_previous_topic_from_history():
    answer = response_generator.generar_respuesta(
        "Dame las fuentes",
        "CONSULTA",
        {"status": "ok"},
        [{"url": "https://example.org/fotosintesis", "title": "Fotosíntesis",
          "snippet": "La fotosíntesis transforma energía lumínica en energía química.",
          "tipo": "OFICIAL", "peso": 1.0}],
        [],
        [],
        {"level": "BAJA"},
        history=[{"role": "user", "content": "¿Qué es la fotosíntesis?"}],
    )
    assert "CONTRASTE DE FUENTES" in answer
    assert "Fotosíntesis" in answer


def test_unaligned_official_source_is_not_synthesized_as_convergent_evidence():
    question = "la vacuna mRNA modifica el ADN humano, dame fuentes"
    sources = [
        {"url": "https://example.gov/vaccine", "title": "Vacuna mRNA modifica el ADN humano",
         "snippet": "Información oficial sobre vacuna mRNA y ADN humano", "tipo": "OFICIAL", "peso": 1.0},
        {"url": "https://example.org/factcheck", "title": "La vacuna mRNA modifica el ADN humano",
         "snippet": "La vacuna mRNA no modifica el ADN humano", "tipo": "MEDIATICA", "peso": 0.8},
    ]
    claims = [{
        "texto": "La vacuna mRNA modifica el ADN humano.",
        "fuente": "https://example.gov/vaccine",
    }]
    confidence = {
        "level": "BAJA",
        "breakdown": [
            {"fuente": "https://example.gov/vaccine", "aplica": False},
            {"fuente": "https://example.org/factcheck", "aplica": False},
        ],
    }
    answer = response_generator.generar_respuesta(
        question, "CONSULTA", {"status": "ok"}, sources, claims, [], confidence
    )
    assert "No puedo verificarlo con las fuentes disponibles." in answer
    assert "convergen parcialmente" not in answer


def test_english_dna_claim_is_rendered_in_spanish_after_independent_corroboration():
    url_a = "https://example.gov/dna"
    url_b = "https://independent-lab.org/dna"
    claim_a = {
        "texto": "DNA (deoxyribonucleic acid) is the molecule that stores genetic information.",
        "fuente": url_a,
    }
    claim_b = {
        "texto": "El ácido desoxirribonucleico (ADN) es la molécula que almacena información genética.",
        "fuente": url_b,
    }
    answer = response_generator.generar_respuesta(
        "¿Qué es el ADN?",
        "CONSULTA",
        {"status": "ok"},
        [
            {"url": url_a, "tipo": "OFICIAL", "title": "DNA definition", "snippet": claim_a["texto"]},
            {"url": url_b, "tipo": "DESCONOCIDA", "title": "ADN", "snippet": claim_b["texto"]},
        ],
        [claim_a, claim_b],
        [],
        {"level": "MEDIA"},
    )
    assert answer.startswith("El ADN (ácido desoxirribonucleico)")


def test_conspiracy_domain_is_not_auto_blacklisted_but_needs_independent_corroboration():
    claim_a = {
        "texto": "El documento describe una anomalía medida mediante un protocolo reproducible.",
        "fuente": "https://conspiracy-research.example/report",
    }
    claim_b = {
        "texto": "El documento describe una anomalía medida mediante un protocolo reproducible.",
        "fuente": "https://independent-lab.example/study",
    }
    sources = [
        {"url": claim_a["fuente"], "tipo": "DESCONOCIDA"},
        {"url": claim_b["fuente"], "tipo": "PRIMARIA"},
    ]
    assert response_generator._respaldo_claim(
        claim_a, sources, {"level": "BAJA"}, [claim_a, claim_b]
    )
