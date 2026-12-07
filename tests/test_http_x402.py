"""Tests for pure-stdlib Streamable HTTP /mcp + Coinbase x402 v2 paywall."""

from __future__ import annotations

import base64
import json
from pathlib import Path
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from bazaar_seo_geo.http_server import (
    BASE_CAIP2_NETWORK,
    BASE_USDC_CONTRACT,
    DEFAULT_PAY_TO,
    handle_http_mcp,
    make_http_handler,
)
from http.server import ThreadingHTTPServer


class TestHttpX402Server(unittest.TestCase):
    def test_unpaid_402_and_invalid_signature_rejection_differs(self) -> None:
        status_init, hdrs_init, body_init = handle_http_mcp(
            "POST",
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}}).encode(),
            {},
        )
        self.assertEqual(status_init, 200)
        self.assertTrue(hdrs_init.get("Mcp-Session-Id", "").startswith("bsg-"))
        self.assertEqual(body_init["result"]["serverInfo"]["name"], "bazaar-seo-geo")

        status_list, _, body_list = handle_http_mcp(
            "POST",
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}).encode(),
            {},
        )
        self.assertEqual(status_list, 200)
        names = [t["name"] for t in body_list["result"]["tools"]]
        self.assertEqual(
            names,
            ["seo_serp_waterfall", "seo_domain_geo_audit", "seo_competitor_gap_scan", "seo_compile_compare_pages"],
        )

        # Unpaid call -> HTTP 402 with PAYMENT-REQUIRED base64 header
        call_bytes = json.dumps({
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "seo_serp_waterfall", "arguments": {"query": "best serp api"}},
        }).encode()
        s_unpaid, h_unpaid, b_unpaid = handle_http_mcp("POST", call_bytes, {})
        self.assertEqual(s_unpaid, 402)
        chal1 = json.loads(base64.b64decode(h_unpaid["PAYMENT-REQUIRED"]).decode())
        self.assertEqual(chal1["x402Version"], 2)
        self.assertEqual(chal1["error"], "PAYMENT_REQUIRED")
        self.assertEqual(chal1["accepts"][0]["network"], BASE_CAIP2_NETWORK)
        self.assertEqual(chal1["accepts"][0]["asset"], BASE_USDC_CONTRACT)
        self.assertEqual(chal1["accepts"][0]["payTo"], DEFAULT_PAY_TO)
        self.assertEqual(chal1["accepts"][0]["amount"], "15000")

        # Invalid zero signature -> facilitator returns invalidReason -> HTTP 402 error differs from PAYMENT_REQUIRED
        def _fake_verify_invalid(path: str, payload: dict, **_kw):
            self.assertEqual(path, "/verify")
            return 200, {"isValid": False, "invalidReason": "invalid_exact_evm_signature"}

        bad_pay = base64.b64encode(json.dumps({
            "x402Version": 2,
            "payload": {"signature": "0x" + ("00" * 65), "authorization": {"from": "0x000000000000000000000000000000000000dEaD"}},
        }).encode()).decode()
        s_inv, h_inv, _ = handle_http_mcp(
            "POST",
            call_bytes,
            {"payment-signature": bad_pay},
            facilitator_fn=_fake_verify_invalid,
        )
        self.assertEqual(s_inv, 402)
        chal2 = json.loads(base64.b64decode(h_inv["PAYMENT-REQUIRED"]).decode())
        self.assertNotEqual(chal2["error"], chal1["error"])
        self.assertEqual(chal2["error"], "invalid_exact_evm_signature")

    def test_fail_closed_zero_settlement_when_ssrf_or_tool_fails(self) -> None:
        called = []

        def _fac(path: str, _payload: dict, **_kw):
            called.append(path)
            return 200, {"isValid": True, "payer": "0x1111111111111111111111111111111111111111"}

        good_pay = base64.b64encode(json.dumps({"x402Version": 2, "payload": {"signature": "0x1234"}}).encode()).decode()
        ssrf_call = json.dumps({
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": "seo_domain_geo_audit", "arguments": {"domain": "127.0.0.1"}},
        }).encode()
        s, _, body = handle_http_mcp("POST", ssrf_call, {"payment-signature": good_pay}, facilitator_fn=_fac)
        self.assertEqual(s, 200)
        self.assertTrue(body["result"]["isError"])
        # Crucial invariant: /verify ran, /settle was NEVER called on tool failure
        self.assertEqual(called, ["/verify"])
        inner = json.loads(body["result"]["content"][0]["text"])
        self.assertFalse(inner["x402_settlement"]["settled"])
        self.assertEqual(inner["x402_settlement"]["charged_usd"], 0)

    def test_real_http_loopback_roundtrip_and_vercel_handler_class(self) -> None:
        api_py = Path(__file__).resolve().parent.parent / "api" / "mcp.py"
        self.assertTrue(api_py.is_file())
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_http_handler(endpoint_url="http://127.0.0.1/mcp"))
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            with urlopen(f"http://127.0.0.1:{port}/mcp", timeout=5) as r:
                self.assertEqual(r.status, 200)
                meta = json.loads(r.read().decode())
                self.assertEqual(meta["payment"]["payTo"], DEFAULT_PAY_TO)

            req = Request(
                f"http://127.0.0.1:{port}/mcp",
                data=json.dumps({
                    "jsonrpc": "2.0",
                    "id": 9,
                    "method": "tools/call",
                    "params": {"name": "seo_domain_geo_audit", "arguments": {"domain": "treg.to"}},
                }).encode(),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with self.assertRaises(HTTPError) as ctx:
                urlopen(req, timeout=5)
            self.assertEqual(ctx.exception.code, 402)
            self.assertTrue(ctx.exception.headers.get("PAYMENT-REQUIRED"))
            ctx.exception.close()
        finally:
            srv.shutdown()
            srv.server_close()
            t.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
