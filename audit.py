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
        return {"name": name, "status": "failed",
                "latency_ms": round((time.perf_counter() - started) * 1000),
                "error_type": type(exc).__name__}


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

    async def public_search():
        async with httpx.AsyncClient(
            timeout=search_client.TIMEOUT, follow_redirects=True,
            headers={"User-Agent": search_client.USER_AGENT},
        ) as client:
            ddg = await search_client._duckduckgo("python 3.12 release notes", client)
            bing = await search_client._bing_rss("python 3.12 release notes", client)
        ddg_urls, bing_urls = valid_urls(ddg), valid_urls(bing)
        return {
            "duckduckgo": {"source_count": len(ddg_urls), "sources": ddg[:8],
                           "passed": len(ddg_urls) >= 1},
            "bing_rss": {"source_count": len(bing_urls), "sources": bing[:8],
                         "passed": len(bing_urls) >= 3},
        }

    checks.append(await check("clawifi", clawifi))
    checks.append(await check("webrouter", webrouter))
    checks.append(await check("public_search", public_search))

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
        return {"tor_status": result.get("status"), "error": result.get("error"),
                "onion_url_count": len(urls), "sources": rows[:8],
                "passed": len(urls) >= 1}

    checks.append(await check("ahmia", ahmia))
    passed = sum(1 for item in checks if item.get("passed") is True)
    return {
        "audit": "H27",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "checks": checks,
        "checks_passed": passed,
        "checks_total": len(checks),
        "verdict": "CERTIFICADO" if passed == len(checks) else "PENDIENTE",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    parser.parse_args()
    print(json.dumps(asyncio.run(run_audit()), ensure_ascii=False, indent=2))
