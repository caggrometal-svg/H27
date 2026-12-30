from intent_classifier import classify_intent
from response_generator import _respaldo_claim, generar_respuesta


def test_short_continuation_prompt_is_dialogue_not_web_search():
    assert classify_intent("Qe sige") == "META"
    answer = generar_respuesta("Qe sige", "META", {}, [], [], [], {})
    assert "Dime qué tema quieres revisar" in answer


def test_online_answer_does_not_claim_unverified_connectivity():
    answer = generar_respuesta("estas online?", "META", {}, [], [], [], {})
    assert "Puedo responder dentro de esta sesión" in answer
    assert "búsqueda web o Tor" in answer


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


def test_single_official_source_cannot_support_a_claim_without_corroboration():
    claim = {"texto": "El documento indica este dato.", "fuente": "https://example.gov/document"}
    source = {"url": claim["fuente"], "tipo": "OFICIAL", "peso": 0.5}
    assert not _respaldo_claim(claim, [source], {"level": "BAJA"}, [claim])


def test_identity_and_introduction_phrases_are_meta():
    for question in ("Tu nombre ?", "¿Cómo te llamas?", "¿Cuál es tu nombre?",
                     "Identifícate", "Preséntate", "¿Quién eres?", "¿Qué eres?",
                     "¿Qué haces?", "¿Cómo funcionas?", "¿Estás online?",
                     "¿Estás conectado?", "¿Me entiendes?", "¿Estás disponible?",
                     "¿Puedes hablar?", "Introduce yourself", "Identify yourself",
                     "Are you connected?", "Are you available?"):
        assert classify_intent(question) == "META", question


def test_online_response_separates_chat_availability_from_web_connectivity():
    answer = generar_respuesta("¿Estás online?", "META", {}, [], [], [], {})
    assert "Puedo responder dentro de esta sesión" in answer
    assert "búsqueda web o Tor" in answer


def test_claim_about_planet_identity_does_not_answer_flatness_question():
    claim = {
        "texto": "La Tierra es el tercer planeta desde el Sol.",
        "fuente": "https://example.gov/earth",
    }
    answer = generar_respuesta(
        "la tierra es plana",
        "CONSULTA",
        {"status": "ok"},
        [{"url": claim["fuente"], "tipo": "OFICIAL"}],
        [claim],
        [],
        {"level": "ALTA"},
    )
    assert answer == "No puedo verificarlo con las fuentes disponibles."


def test_questions_about_h27_qualities_are_meta_and_do_not_search():
    from intent_classifier import classify_intent

    for question in ("Tus cualidades?", "¿Cuáles son tus cualidades?",
                     "¿Qué capacidades tienes?", "¿Qué puedes hacer?",
                     "¿Cuáles son tus limitaciones?"):
        assert classify_intent(question) == "META", question
        answer = generar_respuesta(question, "META", {}, [], [], [], {})
        assert answer != "No puedo verificarlo con las fuentes disponibles."
        assert "http" not in answer.lower()


def test_identity_and_capability_questions_are_separated_from_subject_questions():
    from intent_classifier import classify_intent, tipo_meta

    identity_questions = {
        "¿Quién eres?": "IDENTIDAD",
        "¿Qué es H27?": "IDENTIDAD",
        "¿Cómo te llamas?": "IDENTIDAD",
        "¿Qué puedes hacer?": "CAPACIDADES",
        "¿Qué sabes hacer?": "CAPACIDADES",
        "¿Qué cualidades tienes?": "CAPACIDADES",
        "¿Cuáles son tus limitaciones?": "LIMITES",
        "¿Tienes acceso a internet?": "CONEXION",
        "¿Me entiendes?": "DIALOGO",
    }
    for question, expected_type in identity_questions.items():
        assert classify_intent(question) == "META", question
        assert tipo_meta(question) == expected_type, question

    subject_questions = (
        "¿Qué cualidades tiene el ADN?",
        "¿Qué limitaciones tiene la inteligencia artificial?",
        "¿Qué puedes hacer para reducir el consumo eléctrico?",
        "¿Quién eres en la novela?",
        "¿Cómo funciona el motor de combustión?",
        "¿Qué haces en Chile?",
        "¿Qué sabes de la historia de Roma?",
    )
    for question in subject_questions:
        assert classify_intent(question) == "CONSULTA", question


def test_meta_answers_are_specific_and_do_not_claim_human_intelligence():
    from intent_classifier import classify_intent

    cases = {
        "¿Quién eres?": "Soy H27.",
        "¿Qué puedes hacer?": "comparar fuentes",
        "¿Cuáles son tus limitaciones?": "No tengo comprensión humana",
        "¿Tienes acceso a internet?": "búsqueda web",
    }
    for question, expected in cases.items():
        answer = generar_respuesta(question, classify_intent(question), {}, [], [], [], {})
        assert expected.lower() in answer.lower(), question
        assert "http://" not in answer and "https://" not in answer



def test_h27_answers_memory_and_consciousness_without_overclaiming():
    from intent_classifier import classify_intent

    memory = "¿Tienes memoria?"
    consciousness = "¿Tienes conciencia?"
    assert classify_intent(memory) == "META"
    assert classify_intent(consciousness) == "META"
    assert "almacenamiento local" in generar_respuesta(memory, "META", {}, [], [], [], {})
    assert "No tengo conciencia" in generar_respuesta(consciousness, "META", {}, [], [], [], {})
