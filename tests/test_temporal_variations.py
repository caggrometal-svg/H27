import contradiction_detector
import response_generator


def test_temporal_claims_not_contradiction():
    claims = [
        {"texto": "La hora en Tokio es 14:00", "fuente": "https://time-a.example/data"},
        {"texto": "La hora en Tokio es 14:05", "fuente": "https://time-b.example/data"},
    ]
    assert contradiction_detector.detectar_contradicciones(claims) == []
    variations = contradiction_detector.detectar_variaciones_temporales(claims)
    assert len(variations) == 1
    assert variations[0]["tipo"] == "temporal_variation"


def test_temporal_response_uses_latest_supported_claim():
    claims = [
        {"texto": "La hora en Tokio es 14:00", "fuente": "https://time-a.gov/data"},
        {"texto": "La hora en Tokio es 14:05", "fuente": "https://time-b.gov/data"},
    ]
    variations = contradiction_detector.detectar_variaciones_temporales(claims)
    answer = response_generator.generar_respuesta(
        "hora en Tokio",
        "CONSULTA",
        {"status": "ok"},
        [{"url": "https://time-a.gov/data", "tipo": "OFICIAL", "peso": 1.0},
         {"url": "https://time-b.gov/data", "tipo": "OFICIAL", "peso": 1.0}],
        claims,
        variations,
        {"level": "MEDIA"},
    )
    assert "14:05" in answer
