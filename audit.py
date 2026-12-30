"""H27 in-container connectivity audit. Emits JSON and never prints secrets."""
import argparse
import asyncio
import json
import os
import time
from datetime import datetime, timezone
from urllib.parse import urlparse

import httpx
import search_client
import tor_search


def valid_urls(rows):
    valid = []
    for row in rows or []:
        parsed = urlparse(row.get("url", ""))
        if parsed.scheme in ("http", "https") and parsed.hostname:
            host = parsed.hostname.lower()
            if host not in {"localhost", "127.0.0.1", "::1"} and not host.endswith(".example"):
                valid.append(row["url"])
    return valid


async def check(name, operation):
    started = time.perf_counter()
    try:
        data = await operation()
        return {"name": name, "status": "ok",
                "latency_ms": round((time.perf_counter() - started) * 1000), **data}
    except Exception as exc:
        response = getattr(exc, "response", None)
        return {
            "name": name,
            "status": "failed",
            "latency_ms": round((time.perf_counter() - started) * 1000),
            "error_type": type(exc).__name__,
            "http_status": getattr(response, "status_code", None),
        }


async def run_audit():
    checks = []

    async def clawifi():
        rows = await search_client._clawifi("python 3.12 release notes")
        urls = valid_urls(rows)
        return {"provider": "Clawifi", "source_count": len(urls),
                "sources": rows[:8], "passed": len(urls) >= 3}

    async def webrouter():
        rows = await search_client._webrouter("python 3.12 release notes")
        urls = valid_urls(rows)
        return {"provider": "WebRouter", "source_count": len(urls),
                "sources": rows[:8], "passed": len(urls) >= 1}

    async def duckduckgo():
        async with httpx.AsyncClient(
            timeout=search_client.TIMEOUT, follow_redirects=True,
            headers={"User-Agent": search_client.USER_AGENT},
        ) as client:
            rows = await search_client._duckduckgo("python 3.12 release notes", client)
        urls = valid_urls(rows)
        return {"source_count": len(urls), "sources": rows[:8],
                "passed": len(urls) >= 1}

    async def bing_rss():
        async with httpx.AsyncClient(
            timeout=search_client.TIMEOUT, follow_redirects=True,
            headers={"User-Agent": search_client.USER_AGENT},
        ) as client:
            rows = await search_client._bing_rss("python 3.12 release notes", client)
        urls = valid_urls(rows)
        return {"source_count": len(urls), "sources": rows[:8],
                "passed": len(urls) >= 3}

    checks.append(await check("clawifi", clawifi))
    checks.append(await check("webrouter", webrouter))
    checks.append(await check("duckduckgo", duckduckgo))
    checks.append(await check("bing_rss", bing_rss))

    async def fallback_chain():
        async def forced_clawifi_failure(_query):
            raise RuntimeError("audit_forced_clawifi_failure")
        rows, provider, errors = await search_client._buscar_una(
            "python 3.12 release notes",
            "python 3.12 release notes",
            clawifi_fn=forced_clawifi_failure,
        )
        urls = valid_urls(rows)
        return {"provider": provider, "source_count": len(urls),
                "sources": rows[:8], "errors": errors,
                "passed": "WebRouter" in provider and len(urls) >= 1}

    checks.append(await check("fallback_webrouter", fallback_chain))

    async def tor_proxy():
        proxy = os.getenv("H27_TOR_SOCKS_URL", tor_search.DEFAULT_TOR_SOCKS_URL)
        async with httpx.AsyncClient(proxy=proxy, timeout=30.0,
                                     follow_redirects=True) as client:
            response = await client.get("http://check.torproject.org")
        confirmed = "Congratulations. This browser is configured to use Tor" in response.text
        return {"http_status": response.status_code, "tor_confirmation": confirmed,
                "passed": response.status_code == 200 and confirmed}

    checks.append(await check("tor_proxy", tor_proxy))

    async def ahmia():
        result = await tor_search.buscar_tor(
            "servicios ocultos relacionados con seguridad informática"
        )
        rows = result.get("results", [])
        urls = [row.get("url", "") for row in rows
                if tor_search._onion_target(row.get("url"))]
        return {
            "tor_status": result.get("status"),
            "http_status": result.get("http_status"),
            "form_token_detected": result.get("form_token_detected", False),
            "result_markup_detected": result.get("result_markup_detected", False),
            "onion_url_count": len(urls),
            "query_attempts": result.get("query_attempts", 0),
            "query_used": result.get("query_used"),
            "error": result.get("error"),
            "sources": rows[:8],
            "passed": len(urls) >= 1,
        }

    checks.append(await check("ahmia", ahmia))

    async def rate_limit_store():
        import main
        await main.redis_client.ping()
        return {"provider": "Render Key Value", "passed": True}

    checks.append(await check("rate_limit_store", rate_limit_store))


    async def rate_limit_51():
        import uuid
        import main
        test_ip = "2001:db8::" + uuid.uuid4().hex
        transport = httpx.ASGITransport(app=main.app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://h27.internal"
        ) as client:
            statuses = []
            for _ in range(50):
                response = await client.post(
                    "/chat",
                    headers={"X-Forwarded-For": test_ip},
                    json={"message": "hola"},
                )
                statuses.append(response.status_code)
                if response.status_code != 200:
                    break
            final = await client.post(
                "/chat",
                headers={"X-Forwarded-For": test_ip},
                json={"message": "hola"},
            )
        return {
            "first_50_statuses": statuses,
            "request_51_status": final.status_code,
            "passed": len(statuses) == 50 and all(code == 200 for code in statuses)
                      and final.status_code == 429,
        }

    checks.append(await check("rate_limit_51", rate_limit_51))


    async def health_endpoint():
        import main
        body = await main.health()
        return {
            "http_status": 200,
            "body_status": body.get("status"),
            "deployment_commit": body.get("deployment_commit"),
            "passed": body.get("status") == "ok",
        }

    checks.append(await check("health", health_endpoint))

    async def cors_android():
        from pathlib import Path
        import main
        origins = []
        for middleware in main.app.user_middleware:
            if getattr(middleware.cls, "__name__", "") == "CORSMiddleware":
                origins = middleware.kwargs.get("allow_origins", [])
                break
        config_path = Path(__file__).with_name("capacitor.config.ts")
        config = config_path.read_text(encoding="utf-8")
        required_origins = {"https://localhost", "capacitor://localhost"}
        enabled = "CapacitorHttp" in config and "enabled: true" in config
        return {
            "required_origins": sorted(required_origins),
            "configured_origins": origins,
            "capacitor_http_enabled": enabled,
            "passed": required_origins.issubset(set(origins)) and enabled,
        }

    checks.append(await check("cors_android_config", cors_android))
    passed = sum(1 for item in checks if item.get("passed") is True)
    return {
        "audit": "H27",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "checks": checks,
        "checks_passed": passed,
        "checks_total": len(checks),
        "clawifi_api_key_configured": bool(os.getenv("CLAWIFI_API_KEY")),
        "manual_checks": {
            "android_webview_physical": {
                "status": "not_executable",
                "passed": False,
                "reason": "Requires installed APK, physical Android device and Chrome Remote Inspection.",
            }
        },
        "verdict": "PENDIENTE" if passed == len(checks) else "NO CERTIFICADO",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    parser.parse_args()
    print(json.dumps(asyncio.run(run_audit()), ensure_ascii=False, indent=2))
