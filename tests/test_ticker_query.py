import query_builder


def test_build_query_preserves_exchange_ticker():
    query = query_builder.construir_query("H9LA:GR")
    assert "H9LA:GR" in query or "GR" in query.split()
