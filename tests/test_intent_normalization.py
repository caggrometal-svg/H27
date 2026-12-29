import intent_classifier


def test_classify_intent_collapses_repeated_whitespace():
    assert intent_classifier.classify_intent("  hola   ") == "SALUDO"
    assert intent_classifier.classify_intent("  hola   mundo  ") == "CONSULTA"
