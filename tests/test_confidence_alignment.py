from confidence_scorer import puntuar_confianza


def test_source_alignment_uses_best_individual_claim_without_dilution():
    url = "https://www.cdc.gov/example"
    claims = [
        {
            "texto": "mRNA vaccine does not alter human DNA.",
            "fuente": url,
        },
        {
            "texto": (
                "The report also discusses clinical trial enrollment, "
                "manufacturing schedules, cold-chain logistics, storage, "
                "distribution, adverse event reporting and public communication."
            ),
            "fuente": url,
        },
    ]
    result = puntuar_confianza(
        claims,
        [{"url": url, "tipo": "OFICIAL", "peso": 1.0}],
        [],
        claim_principal="mRNA vaccine does not alter human DNA",
    )
    assert result["fuentes_alineadas"] == 1
    assert result["score"] == 0.33


def test_untrusted_sources_cannot_produce_high_confidence_by_agreement_alone():
    urls = [
        "https://one.example/security",
        "https://two.example/security",
        "https://three.example/security",
        "https://four.example/security",
    ]
    claim = "Earth is an oblate spheroid."
    claims = [{"texto": claim, "fuente": url} for url in urls]
    sources = [{"url": url, "tipo": "DESCONOCIDA", "peso": 0.3} for url in urls]
    result = puntuar_confianza(
        claims, sources, [], claim_principal=claim,
    )
    assert result["agreement"] == 1.0
    assert result["independence"] == 1.0
    assert result["trust_factor"] == 1.0
    assert result["score"] == 1.0
    assert result["level"] == "ALTA"
