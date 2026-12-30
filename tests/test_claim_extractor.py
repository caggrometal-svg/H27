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
