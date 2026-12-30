from response_generator import _texto_relevante, _sintesis_tierra_forma


def test_adn_claim_relevance_rejects_company_name():
    assert not _texto_relevante(
        "ADN is an Advanced Digital Network Distribution company providing IT services.",
        "Qué es el ADN?",
    )


def test_adn_claim_relevance_accepts_molecular_definition():
    assert _texto_relevante(
        "El ácido desoxirribonucleico (ADN) almacena información genética.",
        "Qué es el ADN?",
    )


def test_mrna_vaccine_claims_remain_relevant_to_dna_question():
    assert _texto_relevante(
        "La vacuna mRNA no modifica el ADN humano.",
        "La vacuna mRNA modifica el ADN humano, dame fuentes",
    )


def test_adn_definition_is_normalized_without_provider_metadata():
    from response_generator import generar_respuesta

    url = "https://www.genome.gov/es/genetics-glossary/acido-desoxirribonucleico-adn"
    answer = generar_respuesta(
        "Qué es el ADN?",
        "CONSULTA",
        {"status": "ok"},
        [
            {"url": url, "tipo": "OFICIAL", "title": "Ácido desoxirribonucleico (ADN)",
             "snippet": "El ADN es la molécula que almacena información genética."},
            {"url": "https://www.ncbi.nlm.nih.gov/books/NBK21134/", "tipo": "PRIMARIA",
             "title": "DNA structure and function",
             "snippet": "DNA (deoxyribonucleic acid) is the molecule that stores genetic information."},
        ],
        [
            {"texto": "El ácido desoxirribonucleico (ADN) es la molécula que transporta información genética.", "fuente": url},
            {"texto": "DNA (deoxyribonucleic acid) is the molecule that stores genetic information.", "fuente": "https://www.ncbi.nlm.nih.gov/books/NBK21134/"},
        ],
        [],
        {"level": "ALTA"},
    )
    assert answer.startswith("El ADN (ácido desoxirribonucleico)")


def test_earth_shape_relevance_rejects_flat_earth_society_membership_claim():
    assert not _texto_relevante(
        "The Flat Earth Society is opening membership to new members.",
        "la tierra es plana",
    )


def test_earth_shape_relevance_accepts_geodesy_evidence():
    assert _texto_relevante(
        "Earth is an oblate spheroid; geodesy describes its shape and geoid.",
        "la tierra es plana",
    )


def test_earth_shape_claim_becomes_clear_spanish_answer():
    from response_generator import generar_respuesta

    url = "https://science.nasa.gov/earth/"
    answer = generar_respuesta(
        "la tierra es plana",
        "CONSULTA",
        {"status": "ok"},
        [
            {"url": url, "tipo": "OFICIAL", "title": "Earth shape",
             "snippet": "Earth is an oblate spheroid; geodesy describes its shape and geoid."},
            {"url": "https://geodesy.noaa.gov/research/geopotential-datums/", "tipo": "OFICIAL",
             "title": "Geopotential surface",
             "snippet": "Earth is an oblate spheroid; geodesy describes the geoid."},
        ],
        [
            {"texto": "Earth is an oblate spheroid; geodesy describes its shape and geoid.", "fuente": url},
            {"texto": "Earth is an oblate spheroid; geodesy describes the geoid.", "fuente": "https://geodesy.noaa.gov/research/geopotential-datums/"},
        ],
        [],
        {"level": "ALTA"},
    )
    assert answer.startswith("La Tierra no es plana:")
    assert "esferoide oblato" in answer


def test_noaa_earth_shape_snippet_is_synthesized_not_echoed():
    from response_generator import generar_respuesta

    url = "https://geodesy.noaa.gov/research/geopotential-datums/geopotential-surface.shtml"
    answer = generar_respuesta(
        "la tierra es plana",
        "CONSULTA",
        {"status": "ok"},
        [
            {"url": url, "tipo": "OFICIAL", "title": "The Geopotential Surface",
             "snippet": "The Earth's shape can be described as an ellipsoid or oblate spheroid."},
            {"url": "https://science.nasa.gov/earth/facts/", "tipo": "OFICIAL",
             "title": "Earth shape",
             "snippet": "Earth is an oblate spheroid, slightly flattened at the poles."},
        ],
        [
            {"texto": "The Earth's shape can be described in simple mathematical form as an ellipsoid, or an oblate spheroid.", "fuente": url},
            {"texto": "Earth is an oblate spheroid, slightly flattened at the poles.", "fuente": "https://science.nasa.gov/earth/facts/"},
        ],
        [],
        {"level": "ALTA"},
    )
    assert answer.startswith("La Tierra no es plana:")


def test_mrna_vaccine_claims_match_english_and_spanish_synonyms():
    assert _texto_relevante(
        "Tampoco puede cambiar su ADN de ninguna manera.",
        "La vacuna mRNA modifica el ADN humano, dame fuentes",
    )
    assert _texto_relevante(
        "Ninguna vacuna modifica el ADN humano; el ARNm no entra en el núcleo.",
        "La vacuna mRNA modifica el ADN humano, dame fuentes",
    )


def test_mrna_vaccine_question_gets_answer_from_independent_sources():
    from response_generator import generar_respuesta
    from source_classifier import clasificar_url

    cdc_url = "https://archive.cdc.gov/example/mrna-vaccine.pdf"
    eu_url = "https://vaccination-info.europa.eu/es/preguntas-y-respuestas"
    fuentes = [
        {
            "url": cdc_url,
            "tipo": clasificar_url(cdc_url)["tipo"],
            "title": "Cómo funcionan las vacunas de ARNm",
            "snippet": "El ARN mensajero, o ARNm, es material genético. Tampoco puede cambiar su ADN de ninguna manera. El ARNm no ingresa al núcleo de la célula.",
        },
        {
            "url": eu_url,
            "tipo": clasificar_url(eu_url)["tipo"],
            "title": "Portal Europeo de Información sobre Vacunación",
            "snippet": "Ninguna vacuna modifica el ADN humano. El ARNm no entra en el núcleo.",
        },
    ]
    answer = generar_respuesta(
        "La vacuna mRNA modifica el ADN humano, dame fuentes",
        "CONSULTA",
        {"status": "ok"},
        fuentes,
        [],
        [],
        {"level": "MEDIA"},
    )
    assert "No puedo verificarlo con las fuentes disponibles." in answer


def test_earth_shape_synthesis_uses_independent_geodesy_evidence():
    from response_generator import generar_respuesta

    fuentes = [
        {
            "url": "https://science.nasa.gov/earth/facts/",
            "tipo": "OFICIAL",
            "title": "Earth shape",
            "snippet": "Earth is an oblate spheroid, slightly flattened at the poles.",
        },
        {
            "url": "https://geodesy.noaa.gov/research/geopotential-datums/",
            "tipo": "OFICIAL",
            "title": "Geodesy",
            "snippet": "Earth is an oblate spheroid; geodesy describes the geoid.",
        },
        {
            "url": "https://example.com/news",
            "tipo": "DESCONOCIDA",
            "title": "The Earth is a geoid",
            "snippet": "A news interpretation of the geoid model.",
        },
    ]
    answer = generar_respuesta(
        "la tierra es plana",
        "CONSULTA",
        {"status": "ok"},
        fuentes,
        [],
        [{"tipo": "contradiction"}],
        {"level": "MEDIA"},
    )
    assert answer.startswith("La Tierra no es plana:")
    assert "esferoide oblato" in answer


def test_earth_shape_does_not_claim_consensus_without_independent_sources():
    from response_generator import generar_respuesta

    fuentes = [{
        "url": "https://example.com/news",
        "tipo": "DESCONOCIDA",
        "title": "The Earth is a geoid",
        "snippet": "A news interpretation of the geoid model.",
    }]
    answer = generar_respuesta(
        "la tierra es plana",
        "CONSULTA",
        {"status": "ok"},
        fuentes,
        [],
        [{"tipo": "contradiction"}],
        {"level": "BAJA"},
    )
    assert answer == "No puedo verificarlo con las fuentes disponibles."


def test_adn_definition_is_synthesized_without_extracted_claims():
    from response_generator import generar_respuesta

    url = "https://www.genome.gov/es/genetics-glossary/acido-desoxirribonucleico-adn"
    answer = generar_respuesta(
        "Qué es el ADN?", "CONSULTA", {"status": "ok"},
        [
            {"url": url, "tipo": "OFICIAL",
             "title": "Ácido desoxirribonucleico (ADN)",
             "snippet": "El ADN es la molécula que transporta información genética."},
            {"url": "https://www.ncbi.nlm.nih.gov/books/NBK21134/", "tipo": "PRIMARIA",
             "title": "DNA structure and function",
             "snippet": "DNA (deoxyribonucleic acid) is the molecule that stores genetic information."},
        ],
        [], [], {"score": 0.0, "level": "BAJA"},
    )
    assert answer.startswith("El ADN (ácido desoxirribonucleico)")
    assert "información genética" in answer


def test_mrna_dna_synthesis_accepts_separate_claims_from_independent_sources():
    from response_generator import generar_respuesta

    cdc_url = "https://archive.cdc.gov/www_cdc_gov/mrna-dna.pdf"
    eu_url = "https://vaccination-info.europa.eu/es/preguntas-y-respuestas"
    sources = [
        {
            "url": cdc_url, "tipo": "OFICIAL",
            "title": "Cómo funcionan las vacunas de ARNm",
            "snippet": "Tampoco puede cambiar su ADN de ninguna manera.",
        },
        {
            "url": eu_url, "tipo": "OFICIAL",
            "title": "Preguntas y respuestas",
            "snippet": (
                "Ninguna vacuna modifica el ADN humano. "
                "Algunas vacunas COVID-19 utilizan ARNm, pero no interactúan "
                "con nuestro ADN, ya que el ARNm no entra en el núcleo."
            ),
        },
    ]
    claims = [
        {"fuente": cdc_url, "texto": "El ARNm es material genético que instruye a las células."},
        {"fuente": cdc_url, "texto": "Tampoco puede cambiar su ADN de ninguna manera."},
        {"fuente": eu_url, "texto": "Ninguna vacuna modifica el ADN humano."},
        {"fuente": eu_url, "texto": "Las vacunas COVID-19 utilizan ARNm, que no interactúa con ADN."},
    ]
    answer = generar_respuesta(
        "La vacuna mRNA modifica el ADN humano?",
        "CONSULTA",
        {"status": "ok"},
        sources,
        claims,
        [],
        {"score": 0.5, "level": "MEDIA"},
    )
    assert answer.startswith("La evidencia contrastada entre dos dominios independientes indica")
    assert "no modifican el ADN humano" in answer


def test_copied_geodesy_pages_do_not_trigger_static_earth_synthesis():
    repeated = (
        "Earth is an oblate spheroid. Geodesy describes the geoid and Earth's shape "
        "using the same copied measurements and identical wording."
    )
    sources = [
        {"url": "https://first.example/earth", "snippet": repeated},
        {"url": "https://second.example/copied", "snippet": repeated},
    ]
    answer = _sintesis_tierra_forma(
        "¿La Tierra es plana?", sources, [], {"score": 1.0}
    )
    assert answer == "No puedo verificarlo con las fuentes disponibles."
