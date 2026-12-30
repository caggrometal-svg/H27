from claim_extractor import extraer_claims


def test_claim_extractor_removes_provider_hero_label_and_markdown_heading():
    snippet = """DNA_hero

## Definición

updated: December 10, 2026

El ácido desoxirribonucleico (ADN) almacena información genética."""
    claims = extraer_claims(snippet, {"url": "https://www.genome.gov/"})
    assert claims
    assert claims[0]["texto"].startswith("El ácido desoxirribonucleico")
    assert "DNA_hero" not in claims[0]["texto"]
    assert "## Definición" not in claims[0]["texto"]
    assert "updated:" not in claims[0]["texto"]


def test_claim_extractor_removes_provider_research_question_prefix():
    snippet = """# The Geopotential Surface

Research question: How can we define the physical shape of the Earth?

The Earth's shape can be described as an oblate spheroid."""
    claims = extraer_claims(snippet, {"url": "https://geodesy.noaa.gov/"})
    assert claims
    assert claims[0]["texto"].startswith("The Earth's shape")
    assert "Research question:" not in claims[0]["texto"]


def test_claim_extractor_discards_pdf_table_of_contents_noise():
    snippet = (
        "47 © FUOC • PID_00269891 Fundamentos de seguridad informática "
        "3.2.1. La autenticación 47 3.2.2. La autorización 49"
    )
    claims = extraer_claims(snippet, {"url": "https://example.org/security.pdf"})
    assert claims == []


def test_claim_extractor_captures_vaccine_and_dna_in_separate_sentences():
    snippet = (
        "Ninguna vacuna modifica el ADN humano ni interactúa con él. "
        "El ADN se almacena en el núcleo de nuestras células. "
        "Algunas vacunas COVID-19 utilizan ARNm, pero no interactúan con "
        "nuestro ADN de ninguna manera, ya que el ARNm no entra en el núcleo."
    )
    claims = extraer_claims(
        snippet,
        {"url": "https://vaccination-info.europa.eu/es/preguntas-y-respuestas"},
    )
    import re
    assert any(
        re.search(r"\badn\b", claim["texto"].lower())
        and re.search(r"\barnm\b", claim["texto"].lower())
        for claim in claims
    )
