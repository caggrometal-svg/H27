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
    assert answer == "No puedo verificarlo con las fuentes disponibles."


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


def test_adn_claim_is_relevant_to_adn_question():
    claim = {
        "texto": "El ADN almacena la información genética de los seres vivos.",
        "fuente": "https://example.gov/adn",
    }
    answer = response_generator.generar_respuesta(
        "Qe es el adn?",
        "CONSULTA",
        {"status": "ok"},
        [{"url": claim["fuente"], "tipo": "OFICIAL", "peso": 1.0}],
        [claim],
        [],
        {"level": "ALTA"},
    )
    assert answer == claim["texto"]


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
