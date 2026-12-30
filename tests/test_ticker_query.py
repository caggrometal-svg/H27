import query_builder


def test_build_query_preserves_exchange_ticker():
    query = query_builder.construir_query("H9LA:GR")
    assert "H9LA:GR" in query or "GR" in query.split()



def test_build_query_removes_search_instructions_but_keeps_subject_terms():
    query = query_builder.construir_query(
        "Busca fuentes verificables sobre Ahmia, el buscador de servicios onion"
    )
    terms = query.split()
    assert "ahmia" in terms
    assert "onion" in terms
    assert "busca" not in terms
    assert "fuentes" not in terms
    assert "verificables" not in terms


def test_build_query_preserves_crypto_pair_ticker():
    query = query_builder.construir_query("BTC:USD")
    assert "BTC:USD" in query
