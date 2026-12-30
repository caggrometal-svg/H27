from intent_classifier import classify_intent
from response_generator import _respaldo_claim, generar_respuesta


def test_short_continuation_prompt_is_dialogue_not_web_search():
    assert classify_intent("Qe sige") == "META"
    answer = generar_respuesta("Qe sige", "META", {}, [], [], [], {})
    assert "Dime qué tema quieres revisar" in answer


def test_online_answer_confirms_the_live_request_without_overclaiming():
    answer = generar_respuesta("estas online?", "META", {}, [], [], [], {})
    assert "Recibí tu mensaje" in answer
    assert "servidor está respondiendo ahora" in answer


def test_medium_global_confidence_does_not_verify_an_individual_claim():
    claim = {"texto": "Una afirmación no corroborada.", "fuente": "https://example.net/story"}
    source = {"url": "https://example.net/story", "tipo": "DESCONOCIDA", "peso": 0.3}
    confidence = {"level": "MEDIA", "score": 0.6}
    assert not _respaldo_claim(claim, [source], confidence, [claim])


def test_two_distinct_domains_repeating_the_same_claim_can_corroborate():
    a = {"texto": "La afirmación se repite literalmente.", "fuente": "https://one.example/story"}
    b = {"texto": "La afirmación se repite literalmente.", "fuente": "https://two.example/story"}
    sources = [
        {"url": a["fuente"], "tipo": "DESCONOCIDA", "peso": 0.3},
        {"url": b["fuente"], "tipo": "DESCONOCIDA", "peso": 0.3},
    ]
    assert _respaldo_claim(a, sources, {"level": "BAJA"}, [a, b])


def test_official_primary_source_can_support_a_claim():
    claim = {"texto": "El documento indica este dato.", "fuente": "https://example.gov/document"}
    source = {"url": claim["fuente"], "tipo": "OFICIAL", "peso": 1.0}
    assert _respaldo_claim(claim, [source], {"level": "BAJA"}, [claim])
