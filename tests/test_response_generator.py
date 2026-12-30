from response_generator import _texto_relevante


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
