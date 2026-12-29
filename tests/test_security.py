from fastapi.testclient import TestClient

import main


def setup_function():
    main._REQUESTS_BY_IP.clear()
    main._LAST_CLEANUP = main.time.monotonic()


def test_rate_limit_returns_429_after_threshold():
    client = TestClient(main.app)
    for _ in range(20):
        response = client.post("/chat", json={"message": "hola"})
        assert response.status_code == 200
    limited = client.post("/chat", json={"message": "hola"})
    assert limited.status_code == 429
    assert limited.json()["error"] == "rate_limit"
    assert limited.headers.get("Retry-After")
    assert limited.json()["retry_after"] == int(limited.headers["Retry-After"])


def test_cors_blocks_unknown_origin():
    client = TestClient(main.app)
    response = client.options(
        "/chat",
        headers={
            "Origin": "http://evil.com",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Content-Type",
        },
    )
    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


def test_chat_rejects_null_bytes():
    client = TestClient(main.app)
    response = client.post("/chat", json={"message": "hola\u0000mundo"})
    assert response.status_code == 422


def test_chat_rejects_non_string_message():
    client = TestClient(main.app)
    response = client.post("/chat", json={"message": 123})
    assert response.status_code == 422


def test_chat_rejects_message_over_12000_chars():
    client = TestClient(main.app)
    response = client.post("/chat", json={"message": "x" * 12001})
    assert response.status_code == 422


def test_rate_limit_uses_forwarded_client_ip():
    client = TestClient(main.app)
    ip_a = {"X-Forwarded-For": "198.51.100.11"}
    ip_b = {"X-Forwarded-For": "198.51.100.12"}
    for _ in range(20):
        assert client.post("/chat", headers=ip_a, json={"message": "hola"}).status_code == 200
    assert client.post("/chat", headers=ip_a, json={"message": "hola"}).status_code == 429
    assert client.post("/chat", headers=ip_b, json={"message": "hola"}).status_code == 200


def test_get_and_post_rate_limits_are_independent():
    client = TestClient(main.app)
    headers = {"X-Forwarded-For": "198.51.100.88"}
    for _ in range(60):
        assert client.get("/health", headers=headers).status_code == 200
    for _ in range(20):
        assert client.post("/chat", headers=headers, json={"message": "hola"}).status_code == 200
    limited_get = client.get("/health", headers=headers)
    assert limited_get.status_code == 429
    assert limited_get.json()["error"] == "rate_limit"
    assert limited_get.headers.get("Retry-After")
    assert limited_get.json()["retry_after"] == int(limited_get.headers["Retry-After"])
    limited_post = client.post("/chat", headers=headers, json={"message": "hola"})
    assert limited_post.status_code == 429
    assert limited_post.headers.get("Retry-After")
