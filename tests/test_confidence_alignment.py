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
    assert result["score"] == 0.8
