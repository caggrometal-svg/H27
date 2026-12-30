import confidence_scorer


def test_official_source_no_alignment_does_not_add():
    principal = "alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima mike november oscar papa quebec romeo sierra tango"
    sources = [{"url": "https://example.gov/data", "tipo": "OFICIAL", "peso": 1.0,
                "snippet": "alpha"}]
    result = confidence_scorer.puntuar_confianza([], sources, [], claim_principal=principal)
    assert result["breakdown"][0]["jaccard"] == 0.05
    assert result["breakdown"][0]["aplica"] is False
    assert result["breakdown"][0]["aporte"] == 0.0


def test_official_source_with_alignment_adds():
    sources = [{"url": "https://example.gov/data", "tipo": "OFICIAL", "peso": 1.0,
                "snippet": "alpha bravo charlie delta"}]
    result = confidence_scorer.puntuar_confianza([], sources, [],
                                                  claim_principal="alpha bravo charlie delta echo")
    assert result["breakdown"][0]["jaccard"] > 0.15
    assert result["breakdown"][0]["aplica"] is True
    assert result["breakdown"][0]["aporte"] == 0.15


def test_contradiction_with_strong_source_penalizes():
    sources = [
        {"url": "https://a.gov/a", "tipo": "OFICIAL", "peso": 1.0,
         "snippet": "vaccine evidence supports efficacy"},
        {"url": "https://b.gov/b", "tipo": "OFICIAL", "peso": 0.9,
         "snippet": "vaccine evidence rejects efficacy"},
    ]
    contradiction = [{"fuente_a": "https://a.gov/a", "fuente_b": "https://b.gov/b"}]
    result = confidence_scorer.puntuar_confianza([], sources, contradiction,
                                                  claim_principal="vaccine evidence efficacy")
    assert result["contradicciones_aplicadas"] == 1
    assert result["score"] == 0.65


def test_empty_search_penalizes():
    result = confidence_scorer.puntuar_confianza([], [], [])
    assert result["score"] == 0.25
    assert result["level"] == "BAJA"
    assert result["breakdown"] == []


def test_breakdown_reflects_every_source():
    sources = [{"url": f"https://source{i}.gov/item", "tipo": "OFICIAL", "peso": 1.0,
                "snippet": "claim matching evidence"} for i in range(5)]
    result = confidence_scorer.puntuar_confianza([], sources, [],
                                                  claim_principal="claim matching evidence")
    assert len(result["breakdown"]) == 5


def test_breakdown_schema_strict():
    source = {"url": "https://source.gov/item", "tipo": "OFICIAL", "peso": 1.0,
              "snippet": "claim matching evidence"}
    result = confidence_scorer.puntuar_confianza([], [source], [],
                                                  claim_principal="claim matching evidence")
    assert set(result["breakdown"][0]) == {
        "fuente", "tipo", "peso", "jaccard", "aporte", "aplica", "razon"
    }


def test_exact_015_alignment_does_not_add():
    principal = "alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima mike november oscar papa quebec romeo sierra tango"
    source = {"url": "https://example.gov/data", "tipo": "OFICIAL", "peso": 1.0,
              "snippet": "alpha bravo charlie"}
    result = confidence_scorer.puntuar_confianza([], [source], [], claim_principal=principal)
    assert result["breakdown"][0]["jaccard"] == 0.15
    assert result["breakdown"][0]["aporte"] == 0.0
    assert result["breakdown"][0]["aplica"] is False



def test_named_entity_in_query_aligns_official_source():
    source = {"url": "https://ahmia.fi/", "tipo": "OFICIAL", "peso": 1.0,
              "title": "Ahmia — Search Tor Hidden Services", "snippet": ""}
    result = confidence_scorer.puntuar_confianza(
        [], [source], [], claim_principal="Busca fuentes verificables sobre Ahmia, el buscador de servicios onion"
    )
    assert result["fuentes_alineadas"] == 1
    assert result["breakdown"][0]["aplica"] is False
    assert "entidad_ancla" in result["breakdown"][0]["razon"]
    assert result["score"] == 0.5


def test_earth_shape_terms_align_with_noaa_geodesy_source():
    source = {
        "url": "https://geodesy.noaa.gov/research/geopotential-datums/geopotential-surface.shtml",
        "tipo": "OFICIAL",
        "peso": 1.0,
        "snippet": "The Earth's shape can be described as an ellipsoid or an oblate spheroid.",
    }
    result = confidence_scorer.puntuar_confianza(
        [], [source], [], claim_principal="Earth shape oblate spheroid"
    )
    assert result["breakdown"][0]["jaccard"] > 0.15
    assert result["breakdown"][0]["aplica"] is True
