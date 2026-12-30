import confidence_scorer


def test_unverified_source_does_not_inflate_confidence():
    source = {"url": "https://example.gov/data", "tipo": "OFICIAL",
              "title": "Claim matching evidence", "snippet": "claim matching evidence"}
    result = confidence_scorer.puntuar_confianza(
        [], [source], [], claim_principal="claim matching evidence"
    )
    assert result["score"] == 0.0
    assert result["fuentes_alineadas"] == 0
    assert result["breakdown"][0]["razon"] == "sin_claim_verificable"


def test_verified_claim_uses_agreement_and_independence_formula():
    unique_contexts = [
        "laboratory sample cohort alpha microscopy analysis",
        "field survey cohort beta statistical analysis",
        "archival observation cohort gamma replication analysis",
    ]
    sources = [
        {"url": f"https://source{i}.gov/item", "tipo": "OFICIAL",
         "title": f"claim matching evidence dataset {i}",
         "snippet": f"claim matching evidence from independent measurement dataset; {unique_contexts[i]}", "peso": 1.0}
        for i in range(3)
    ]
    claims = [
        {"fuente": item["url"], "texto": "claim matching evidence"}
        for item in sources
    ]
    result = confidence_scorer.puntuar_confianza(
        claims, sources, [], claim_principal="claim matching evidence"
    )
    assert result["agreement"] == 1.0
    assert result["independence"] == 1.0
    assert result["score"] == 1.0
    assert result["fuentes_alineadas"] == 3


def test_contradiction_reduces_factual_score():
    sources = [
        {"url": "https://a.gov/a", "tipo": "OFICIAL", "snippet": "vaccine evidence supports efficacy in blinded trial A with independent participants", "peso": 1.0},
        {"url": "https://b.gov/b", "tipo": "OFICIAL", "snippet": "vaccine evidence supports efficacy in separate cohort B using a different protocol", "peso": 1.0},
    ]
    claims = [
        {"fuente": source["url"], "texto": "vaccine evidence supports efficacy"}
        for source in sources
    ]
    contradiction = [{"fuente_a": "https://a.gov/a", "fuente_b": "https://b.gov/b"}]
    result = confidence_scorer.puntuar_confianza(
        claims, sources, contradiction, claim_principal="vaccine evidence supports efficacy"
    )
    assert result["contradicciones_aplicadas"] == 1
    assert result["score"] == 0.57


def test_empty_search_has_zero_factual_agreement():
    result = confidence_scorer.puntuar_confianza([], [], [])
    assert result["score"] == 0.0
    assert result["level"] == "BAJA"
    assert result["breakdown"] == []


def test_breakdown_reflects_every_source_and_schema():
    sources = [
        {"url": f"https://source{i}.gov/item", "tipo": "OFICIAL",
         "snippet": "claim matching evidence", "peso": 1.0}
        for i in range(5)
    ]
    claims = [
        {"fuente": item["url"], "texto": "claim matching evidence"}
        for item in sources
    ]
    result = confidence_scorer.puntuar_confianza(
        claims, sources, [], claim_principal="claim matching evidence"
    )
    assert len(result["breakdown"]) == 5
    assert set(result["breakdown"][0]) == {
        "fuente", "tipo", "peso", "jaccard", "aporte", "aplica", "alineada", "independiente", "razon"
    }


def test_meta_confidence_is_fixed_without_source_scoring():
    source = {"url": "https://example.gov/", "tipo": "OFICIAL",
              "snippet": "unrelated"}
    result = confidence_scorer.puntuar_confianza(
        [], [source], [], intent="META"
    )
    assert result["score"] == 0.5
    assert result["intent"] == "META"
    assert result["breakdown"] == []


def test_named_entity_without_extracted_claim_is_not_verification():
    source = {"url": "https://ahmia.fi/", "tipo": "OFICIAL",
              "title": "Ahmia Search Tor Hidden Services", "snippet": ""}
    result = confidence_scorer.puntuar_confianza(
        [], [source], [],
        claim_principal="Busca fuentes verificables sobre Ahmia el buscador de servicios onion"
    )
    assert result["fuentes_alineadas"] == 0
    assert result["score"] == 0.0


def test_earth_shape_claim_aligns_with_noaa_geodesy_source():
    source = {
        "url": "https://geodesy.noaa.gov/research/geopotential-datums/geopotential-surface.shtml",
        "tipo": "OFICIAL",
        "snippet": "The Earth's shape can be described as an ellipsoid or an oblate spheroid.",
    }
    claim = {"fuente": source["url"],
             "texto": "Earth shape oblate spheroid ellipsoid"}
    result = confidence_scorer.puntuar_confianza(
        [claim], [source], [], claim_principal="Earth shape oblate spheroid"
    )
    assert result["breakdown"][0]["jaccard"] > 0.15
    assert result["breakdown"][0]["alineada"] is True


def test_copied_page_content_does_not_count_as_independent_confirmation():
    urls = ["https://alpha.example/report", "https://beta.example/copy"]
    repeated = "The same copied report contains identical measurements and identical conclusions."
    sources = [
        {"url": url, "tipo": "DESCONOCIDA", "snippet": repeated}
        for url in urls
    ]
    claims = [{"fuente": url, "texto": "The report contains identical measurements and conclusions."}
              for url in urls]
    result = confidence_scorer.puntuar_confianza(
        claims, sources, [], claim_principal=claims[0]["texto"]
    )
    assert result["agreement"] == 1.0
    assert result["independence"] <= 0.34
    assert result["score"] <= 0.34
    assert sum(item["independiente"] for item in result["breakdown"]) == 1
