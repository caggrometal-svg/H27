import asyncio

from starlette.requests import Request
from starlette.responses import PlainTextResponse

import main


def _request(path="/chat", ip="203.0.113.19"):
    return Request({
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "headers": [(b"x-forwarded-for", ip.encode())],
        "client": (ip, 1234),
        "server": ("test", 80),
    })


def test_memory_rate_limit_fallback_counts_requests():
    key = "h27:test:fallback:unit"
    first = asyncio.run(main._fallback_rate_limit_count(key, 60))
    second = asyncio.run(main._fallback_rate_limit_count(key, 60))
    assert second == first + 1


def test_redis_failure_does_not_break_chat_request(monkeypatch):
    async def redis_down(*args, **kwargs):
        raise main.RedisError("redis unavailable")

    monkeypatch.setattr(main.redis_client, "eval", redis_down)
    async def call_next(_request):
        return PlainTextResponse("chat available")

    response = asyncio.run(main.enforce_rate_limit(_request(), call_next))
    assert response.status_code == 200
    assert response.body == b"chat available"
    assert main.RATE_LIMIT_STORE_MODE == "memory_fallback"


def test_ready_reports_rate_limit_degraded_mode():
    main.RATE_LIMIT_STORE_MODE = "memory_fallback"
    response = asyncio.run(main.ready())
    assert response["status"] == "ready"
    assert response["rate_limit_store_degraded"] is True
    main.RATE_LIMIT_STORE_MODE = "redis"
