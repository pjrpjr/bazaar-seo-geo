"""Standalone unit & MCP stdio JSON-RPC 2.0 tests for bazaar-seo-geo."""

from __future__ import annotations

import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from bazaar_seo_geo.engine import (  # noqa: E402
    ArchiveCacheLite,
    audit_domain_geo,
    compile_geo_site,
    run_serp_waterfall,
)


def _public_dns(host: str, port: int) -> list:
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]


class TestBazaarSeoGeo(unittest.TestCase):
    def test_archive_cache_repeat_hit_and_verified_only_miss(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cache = ArchiveCacheLite(Path(td) / "cache.sqlite3")
            calls = 0

            def fake_tx(method: str, url: str, headers: dict, body: bytes | None, timeout: float) -> tuple[int, str]:
                nonlocal calls
                calls += 1
                if "suggestqueries.google.com" in url:
                    return 200, json.dumps(["best serp api", ["serpapi vs causal bazaar"]])
                return 404, ""

            try:
                r1 = run_serp_waterfall("best serp api", cache=cache, transport=fake_tx)
                self.assertTrue(r1["ok"])
                self.assertFalse(r1["cache_hit"])
                self.assertEqual(r1["price_multiplier"], 1.0)
                first_calls = calls

                r2 = run_serp_waterfall("best serp api", cache=cache, transport=fake_tx)
                self.assertTrue(r2["ok"])
                self.assertTrue(r2["cache_hit"])
                self.assertEqual(r2["price_multiplier"], 0.10)
                self.assertEqual(calls, first_calls)

                # WAF challenge must fail closed and never populate cache
                r_waf = run_serp_waterfall(
                    "blocked kw",
                    cache=cache,
                    transport=lambda m, u, h, b, t: (200, "<title>Just a moment...</title>cf-browser-verification") if "duckduckgo" in u else (0, "err"),
                )
                self.assertFalse(r_waf["ok"])
                self.assertEqual(r_waf["error"], "EMPTY_OR_BLOCKED_SERP")
            finally:
                cache.close()

    def test_domain_audit_and_ssrf_guard(self) -> None:
        self.assertFalse(audit_domain_geo("127.0.0.1")["ok"])
        self.assertFalse(audit_domain_geo("localhost")["ok"])
        res = audit_domain_geo(
            "blocked.example",
            transport=lambda m, u, h, b, t: (200, "<title>Just a moment...</title>cf-browser-verification"),
            dns_resolver=_public_dns,
        )
        self.assertFalse(res["ok"])
        self.assertEqual(res["error"], "WAF_OR_UNREACHABLE")

    def test_mcp_stdio_handshake_and_compile_tool(self) -> None:
        reqs = (
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}) + "\n"
            + json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n"
            + json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}) + "\n"
        )
        proc = subprocess.run(
            [sys.executable, "-m", "bazaar_seo_geo.mcp_server", "serve-mcp"],
            cwd=str(REPO_ROOT),
            input=reqs,
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        )
        lines = [json.loads(ln) for ln in proc.stdout.strip().splitlines() if ln.strip()]
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[0]["result"]["protocolVersion"], "2024-11-05")
        self.assertEqual(len(lines[1]["result"]["tools"]), 4)

    def test_ddg_waf_falls_back_to_stackexchange_wikipedia_github(self) -> None:
        def se_wp_tx(method: str, url: str, headers: dict, body: bytes | None, timeout: float) -> tuple[int, str]:
            if "html.duckduckgo.com" in url:
                return 200, "<title>Just a moment...</title>cf-browser-verification"
            if "api.stackexchange.com" in url:
                return 200, json.dumps({"items": [{"title": "SERP Waterfall &amp; GEO", "link": "https://stackoverflow.com/questions/42", "score": 5, "answer_count": 1}]})
            if "en.wikipedia.org" in url:
                return 200, json.dumps({"query": {"search": [{"title": "Search engine optimization", "snippet": "<span>SEO</span> guide"}]}})
            return 404, ""

        res = run_serp_waterfall("serp waterfall", transport=se_wp_tx)
        self.assertTrue(res["ok"])
        self.assertGreaterEqual(res["serp_count"], 2)
        self.assertEqual(res["served_by"], "osint:stackexchange")
        self.assertEqual(res["serp_results"][1]["url"], "https://en.wikipedia.org/wiki/Search_engine_optimization")


if __name__ == "__main__":
    unittest.main()
