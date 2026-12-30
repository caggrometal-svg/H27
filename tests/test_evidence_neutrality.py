from confidence_scorer import puntuar_confianza
from response_generator import _respaldo_claim
from perspective_builder import construir_perspectiva


CLAIM = "El informe describe resultados medidos mediante un protocolo reproducible."


def test_single_official_source_does_not_auto_validate_a_claim():
    url = "https://agency.gov/report"
    claim = {"texto": CLAIM, "fuente": url}
    sources = [{"url": url, "tipo": "OFICIAL", "peso": 1.0}]
    assert _respaldo_claim(claim, sources, {}, [claim]) is False


def test_two_independent_domains_can_corroborate_without_source_type_preference():
    a = "https://agency.gov/report"
    b = "https://independent-lab.org/paper"
    claims = [
        {"texto": CLAIM, "fuente": a},
        {"texto": CLAIM, "fuente": b},
    ]
    sources = [
        {"url": a, "tipo": "OFICIAL", "peso": 1.0},
        {"url": b, "tipo": "ALTERNATIVA", "peso": 0.5},
    ]
    assert _respaldo_claim(claims[0], sources, {}, claims) is True


def test_confidence_does_not_change_when_source_labels_change():
    urls = ["https://alpha.org/report", "https://beta.net/study"]
    claims = [{"texto": CLAIM, "fuente": url} for url in urls]
    factual = [{"url": urls[0], "tipo": "OFICIAL", "peso": 1.0},
               {"url": urls[1], "tipo": "CORPORATIVA", "peso": 0.4}]
    relabeled = [{"url": urls[0], "tipo": "ALTERNATIVA", "peso": 0.5},
                 {"url": urls[1], "tipo": "DESCONOCIDA", "peso": 0.3}]
    score_a = puntuar_confianza(claims, factual, [], claim_principal=CLAIM)["score"]
    score_b = puntuar_confianza(claims, relabeled, [], claim_principal=CLAIM)["score"]
    assert score_a == score_b


def test_one_domain_cannot_produce_high_independence_confidence():
    url = "https://agency.gov/report"
    claim = {"texto": CLAIM, "fuente": url}
    result = puntuar_confianza([claim], [{"url": url, "tipo": "OFICIAL", "peso": 1.0}],
                               [], claim_principal=CLAIM)
    assert result["score"] <= 0.34


def test_synthesis_does_not_claim_official_sources_are_more_truthful():
    sources = [
        {"url": "https://agency.gov/report", "tipo": "OFICIAL"},
        {"url": "https://independent.org/report", "tipo": "ALTERNATIVA"},
    ]
    claims = [{"texto": CLAIM, "fuente": sources[0]["url"]}]
    summary = construir_perspectiva(sources, claims, [])
    assert "La procedencia no determina la verdad" in summary
    assert "Pesan más las fuentes" not in summary


def test_two_subdomains_of_one_organization_are_not_independent():
    a = "https://archive.agency.gov/report"
    b = "https://research.agency.gov/study"
    claims = [
        {"texto": CLAIM, "fuente": a},
        {"texto": CLAIM, "fuente": b},
    ]
    sources = [
        {"url": a, "tipo": "OFICIAL", "peso": 0.5},
        {"url": b, "tipo": "OFICIAL", "peso": 0.5},
    ]
    assert _respaldo_claim(claims[0], sources, {}, claims) is False


def test_two_domains_copying_the_same_excerpt_are_not_independent():
    a = "https://first.example/report"
    b = "https://second.example/repost"
    repeated = "El informe contiene resultados medidos mediante un protocolo reproducible y conclusiones idénticas."
    claims = [
        {"texto": CLAIM, "fuente": a},
        {"texto": CLAIM, "fuente": b},
    ]
    sources = [
        {"url": a, "tipo": "OFICIAL", "snippet": repeated},
        {"url": b, "tipo": "ALTERNATIVA", "snippet": repeated},
    ]
    assert _respaldo_claim(claims[0], sources, {}, claims) is False
