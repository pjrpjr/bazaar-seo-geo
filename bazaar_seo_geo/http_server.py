"""Pure Python 3 stdlib Streamable HTTP /mcp + Coinbase x402 v2 Base USDC paywall."""

from __future__ import annotations

import base64
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from . import __version__
from .engine import audit_domain_geo, compile_geo_site, run_serp_waterfall, scan_competitor_gaps

MCP_PROTOCOL_VERSION = "2025-06-18"
DEFAULT_PAY_TO = os.environ.get("BAZAAR_X402_PAY_TO", "0x3A12566500467fa34987BB54791E450680Aa4d7B")
BASE_USDC_CONTRACT = "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"
BASE_CAIP2_NETWORK = "eip155:8453"
DEFAULT_FACILITATOR_URL = os.environ.get("X402_FACILITATOR_URL", "https://facilitator.payai.network").rstrip("/")
DEFAULT_ENDPOINT_URL = os.environ.get("BAZAAR_MCP_ENDPOINT_URL", "https://bazaar-seo-geo.vercel.app/mcp")
REPO_URL = "https://github.com/pjrpjr/bazaar-seo-geo"
PORTAL_URL = "https://pjrpjr.github.io/bazaar-seo-geo/"

HTTP_TOOLS: list[dict[str, Any]] = [
    {
        "name": "seo_serp_waterfall",
        "price_micros": 15000,
        "price_usd": 0.015,
        "description": (
            "Run multi-source SERP and commercial-intent keyword waterfall "
            "(Google Suggest, DuckDuckGo, StackExchange, HackerNews, GitHub, Wikipedia; "
            "$0.015 USDC via Base Mainnet x402, $0 on empty/WAF miss)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Search query or commercial keyword seed",
                    "examples": ["best serp api"],
                },
                "max_results": {"type": "integer", "default": 10, "minimum": 1, "maximum": 25},
                "max_keywords": {"type": "integer", "default": 15, "minimum": 1, "maximum": 30},
            },
            "required": ["query"],
            "examples": [{"query": "best serp api", "max_results": 10, "max_keywords": 15}],
        },
    },
    {
        "name": "seo_domain_geo_audit",
        "price_micros": 30000,
        "price_usd": 0.030,
        "description": (
            "SSRF-hardened technical SEO & AI-visibility audit inspecting robots.txt AI crawler rules "
            "(GPTBot, OAI-SearchBot, ChatGPT-User, ClaudeBot, PerplexityBot, Google-Extended), "
            "llms.txt, JSON-LD blocks, sitemap /compare coverage, and Tranco rank ($0.030 USDC via Base x402)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "domain": {
                    "type": "string",
                    "description": "Public domain name (e.g. treg.to)",
                    "examples": ["treg.to"],
                }
            },
            "required": ["domain"],
            "examples": [{"domain": "treg.to"}],
        },
    },
    {
        "name": "seo_competitor_gap_scan",
        "price_micros": 60000,
        "price_usd": 0.060,
        "description": (
            "Audit competitor domains in parallel and extract prioritized AI-visibility, llms.txt, "
            "Schema.org JSON-LD, and /compare/* blindspots ($0.060 USDC via Base Mainnet x402)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "domains": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Public competitor domains (max 4)",
                    "examples": [["treg.to", "serpapi.com"]],
                }
            },
            "required": ["domains"],
            "examples": [{"domains": ["treg.to", "serpapi.com"]}],
        },
    },
    {
        "name": "seo_compile_compare_pages",
        "price_micros": 120000,
        "price_usd": 0.120,
        "description": (
            "Compile sub-50KB zero-CDN /compare/* HTML landing pages, FAQPage/BreadcrumbList JSON-LD, "
            "llms.txt, robots.txt, and sitemap.xml from live or supplied telemetry ($0.120 USDC via Base x402)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "portal_url": {
                    "type": "string",
                    "default": "https://pjrpjr.github.io/bazaar-seo-geo",
                    "examples": ["https://pjrpjr.github.io/bazaar-seo-geo"],
                },
                "domain": {
                    "type": "string",
                    "description": "Optional single competitor domain to live-audit and compile",
                    "examples": ["treg.to"],
                },
            },
            "examples": [{"portal_url": "https://pjrpjr.github.io/bazaar-seo-geo"}],
        },
    },
]

_TOOL_BY_NAME = {t["name"]: t for t in HTTP_TOOLS}


def _b64_json(obj: dict[str, Any]) -> str:
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return base64.b64encode(raw).decode("ascii")


def _decode_payment_header(raw: str) -> dict[str, Any] | None:
    s = (raw or "").strip()
    if not s:
        return None
    try:
        text = s if s.startswith("{") else base64.b64decode(s).decode("utf-8")
        obj = json.loads(text)
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def build_x402_requirements(tool: dict[str, Any], *, pay_to: str = DEFAULT_PAY_TO) -> dict[str, Any]:
    return {
        "scheme": "exact",
        "network": BASE_CAIP2_NETWORK,
        "amount": str(tool["price_micros"]),
        "asset": BASE_USDC_CONTRACT,
        "payTo": pay_to,
        "maxTimeoutSeconds": 300,
        "extra": {"name": "USD Coin", "version": "2"},
    }


def build_x402_challenge(
    tool: dict[str, Any],
    *,
    error_reason: str = "PAYMENT_REQUIRED",
    resource_url: str = DEFAULT_ENDPOINT_URL,
    pay_to: str = DEFAULT_PAY_TO,
) -> dict[str, Any]:
    return {
        "x402Version": 2,
        "error": error_reason,
        "resource": {
            "url": resource_url,
            "description": f"{tool['name']}: {tool['description']}",
            "mimeType": "application/json",
        },
        "accepts": [build_x402_requirements(tool, pay_to=pay_to)],
    }


def facilitator_post(
    path: str,
    payload: dict[str, Any],
    *,
    facilitator_url: str = DEFAULT_FACILITATOR_URL,
    timeout_sec: float = 12.0,
) -> tuple[int, dict[str, Any]]:
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    req = Request(
        f"{facilitator_url}{path}",
        data=body,
        headers={
            "Content-Type": "application/json",
            "User-Agent": f"bazaar-seo-geo/{__version__}",
        },
        method="POST",
    )
    try:
        with urlopen(req, timeout=timeout_sec) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return resp.status, json.loads(raw)
    except HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            return exc.code, json.loads(raw)
        except Exception:
            return exc.code, {"error": raw[:300]}
    except (URLError, TimeoutError, Exception) as exc:
        return 599, {"error": f"facilitator_unreachable: {exc}"}


def _execute_http_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    if name == "seo_serp_waterfall":
        return run_serp_waterfall(
            query=str(args.get("query") or ""),
            max_results=max(1, min(25, int(args.get("max_results") or 10))),
            max_keywords=max(1, min(30, int(args.get("max_keywords") or 15))),
        )
    if name == "seo_domain_geo_audit":
        return audit_domain_geo(str(args.get("domain") or ""))
    if name == "seo_competitor_gap_scan":
        raw_doms = args.get("domains") if isinstance(args.get("domains"), list) else None
        doms = [str(d) for d in raw_doms[:4]] if raw_doms else None
        return scan_competitor_gaps(doms)
    if name == "seo_compile_compare_pages":
        purl = str(args.get("portal_url") or "https://pjrpjr.github.io/bazaar-seo-geo")
        single_dom = str(args.get("domain") or "").strip()
        if single_dom:
            aud = audit_domain_geo(single_dom)
            if not aud.get("ok"):
                return aud
            peer_spec = {
                "captured_at_utc": aud.get("captured_at_utc"),
                "peers": [
                    {
                        "name": single_dom,
                        "domain": single_dom,
                        "category": "Live Audited Target",
                        "pricing_note": "Target domain benchmarked via live probe",
                        "benchmark_usd": 0.05,
                        "structural_gap": ", ".join(aud.get("detected_geo_gaps") or []) or "verified GEO target",
                        **aud,
                    }
                ],
            }
            return compile_geo_site(peer_spec, out_dir=None, portal_url=purl)
        return compile_geo_site(out_dir=None, portal_url=purl)
    raise ValueError(f"Unknown tool: {name}")


def handle_http_mcp(
    method: str,
    raw_body: bytes,
    headers: dict[str, str],
    *,
    endpoint_url: str = DEFAULT_ENDPOINT_URL,
    facilitator_url: str = DEFAULT_FACILITATOR_URL,
    pay_to: str = DEFAULT_PAY_TO,
    facilitator_fn: Any = facilitator_post,
) -> tuple[int, dict[str, str], dict[str, Any] | None]:
    norm_hdrs = {str(k).lower(): str(v) for k, v in headers.items()}
    cors_hdrs = {
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type, Accept, Mcp-Protocol-Version, Mcp-Session-Id, Payment-Signature, X-Payment",
        "Access-Control-Expose-Headers": "Payment-Required, Payment-Response, Mcp-Session-Id",
        "Cache-Control": "no-store",
    }

    if method == "OPTIONS":
        return 204, cors_hdrs, None

    if method == "GET":
        return 200, cors_hdrs, {
            "ok": True,
            "name": "bazaar-seo-geo",
            "version": __version__,
            "transport": "streamable-http",
            "protocolVersion": MCP_PROTOCOL_VERSION,
            "endpoint": endpoint_url,
            "repository": REPO_URL,
            "portal": PORTAL_URL,
            "payment": {
                "protocol": "x402",
                "x402Version": 2,
                "network": BASE_CAIP2_NETWORK,
                "asset": "USDC",
                "assetAddress": BASE_USDC_CONTRACT,
                "payTo": pay_to,
                "facilitator": facilitator_url,
            },
            "tools": [
                {"name": t["name"], "priceUsd": t["price_usd"], "description": t["description"]}
                for t in HTTP_TOOLS
            ],
        }

    if method != "POST":
        return 405, cors_hdrs, {"error": "Method not allowed"}

    try:
        msg = json.loads(raw_body.decode("utf-8"))
    except Exception:
        return 400, cors_hdrs, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}

    if not isinstance(msg, dict):
        return 400, cors_hdrs, {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}

    req_id = msg.get("id")
    rpc_method = str(msg.get("method") or "")
    params = msg.get("params") if isinstance(msg.get("params"), dict) else {}

    if rpc_method == "notifications/initialized" or rpc_method.startswith("notifications/"):
        return 202, cors_hdrs, None

    if rpc_method == "initialize":
        req_proto = str(params.get("protocolVersion") or MCP_PROTOCOL_VERSION)
        sid = norm_hdrs.get("mcp-session-id") or f"bsg-{hashlib.sha256(str(time.time()).encode()).hexdigest()[:12]}"
        return 200, {**cors_hdrs, "Mcp-Session-Id": sid}, {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2024-11-05" if req_proto == "2024-11-05" else MCP_PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "bazaar-seo-geo", "version": __version__},
            },
        }

    if rpc_method == "tools/list":
        return 200, cors_hdrs, {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "tools": [
                    {
                        "name": t["name"],
                        "description": f"{t['description']} [Price: ${t['price_usd']:.3f} USDC via Base Mainnet x402]",
                        "inputSchema": t["inputSchema"],
                    }
                    for t in HTTP_TOOLS
                ]
            },
        }

    if rpc_method == "tools/call":
        tname = str(params.get("name") or "")
        tool = _TOOL_BY_NAME.get(tname)
        if tool is None:
            return 200, cors_hdrs, {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32602, "message": f"Unknown tool: {tname}"},
            }

        def _reject_402(reason: str) -> tuple[int, dict[str, str], dict[str, Any]]:
            chal = build_x402_challenge(tool, error_reason=reason, resource_url=endpoint_url, pay_to=pay_to)
            return 402, {**cors_hdrs, "PAYMENT-REQUIRED": _b64_json(chal)}, chal

        raw_pay = norm_hdrs.get("payment-signature") or norm_hdrs.get("x-payment") or ""
        if not raw_pay:
            return _reject_402("PAYMENT_REQUIRED")

        payment_payload = _decode_payment_header(raw_pay)
        if payment_payload is None:
            return _reject_402("invalid_payment_header: malformed base64 or JSON")

        reqs = build_x402_requirements(tool, pay_to=pay_to)
        x402_ver = int(payment_payload.get("x402Version") or 2)
        v_status, v_body = facilitator_fn(
            "/verify",
            {"x402Version": x402_ver, "paymentPayload": payment_payload, "paymentRequirements": reqs},
            facilitator_url=facilitator_url,
        )
        if not v_body.get("isValid"):
            reason = str(v_body.get("invalidReason") or v_body.get("error") or f"payment_rejected_http_{v_status}")
            return _reject_402(reason)

        targs = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        try:
            out = _execute_http_tool(tname, targs)
        except Exception as exc:
            out = {"ok": False, "error": str(exc)}

        if not out.get("ok"):
            fail_payload = {
                **out,
                "x402_settlement": {"settled": False, "charged_usd": 0, "reason": "verified_only_fail_closed"},
            }
            return 200, cors_hdrs, {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "isError": True,
                    "content": [{"type": "text", "text": json.dumps(fail_payload, ensure_ascii=False)}],
                },
            }

        s_status, s_body = facilitator_fn(
            "/settle",
            {"x402Version": x402_ver, "paymentPayload": payment_payload, "paymentRequirements": reqs},
            facilitator_url=facilitator_url,
        )
        if not s_body.get("success"):
            reason = str(s_body.get("errorReason") or s_body.get("error") or f"settlement_failed_http_{s_status}")
            return _reject_402(reason)

        enriched = {
            **out,
            "x402_settlement": {
                "settled": True,
                "network": BASE_CAIP2_NETWORK,
                "asset": "USDC",
                "payTo": pay_to,
                "amountUsd": tool["price_usd"],
                "transaction": s_body.get("transaction"),
                "payer": s_body.get("payer") or v_body.get("payer"),
            },
        }
        return 200, {**cors_hdrs, "PAYMENT-RESPONSE": _b64_json(s_body)}, {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "isError": False,
                "content": [{"type": "text", "text": json.dumps(enriched, ensure_ascii=False)}],
                "structuredContent": enriched,
            },
        }

    if req_id is None:
        return 204, cors_hdrs, None
    return 200, cors_hdrs, {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {rpc_method}"},
    }


def make_http_handler(
    *,
    endpoint_url: str = DEFAULT_ENDPOINT_URL,
    facilitator_url: str = DEFAULT_FACILITATOR_URL,
    pay_to: str = DEFAULT_PAY_TO,
    facilitator_fn: Any = facilitator_post,
) -> type[BaseHTTPRequestHandler]:
    class BazaarSeoHttpHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:
            return

        def _dispatch(self, method: str) -> None:
            path = self.path.split("?")[0]
            if path not in ("/", "/mcp", "/mcp/", "/api/mcp", "/.well-known/x402", "/healthz"):
                self.send_response(404)
                self.send_header("Content-Type", "application/json")
                body = json.dumps({"error": "Not found", "mcp_endpoint": "/mcp"}).encode("utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if method != "HEAD":
                    self.wfile.write(body)
                return

            if path == "/healthz" and method in ("GET", "HEAD"):
                body = json.dumps({"ok": True, "service": "bazaar-seo-geo", "version": __version__}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if method != "HEAD":
                    self.wfile.write(body)
                return

            clen = int(self.headers.get("Content-Length") or "0")
            raw_body = self.rfile.read(min(clen, 1_048_576)) if clen > 0 else b""
            hdr_dict = {k: v for k, v in self.headers.items()}
            status, out_hdrs, payload = handle_http_mcp(
                method,
                raw_body,
                hdr_dict,
                endpoint_url=endpoint_url,
                facilitator_url=facilitator_url,
                pay_to=pay_to,
                facilitator_fn=facilitator_fn,
            )
            encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else b""
            self.send_response(status)
            if encoded:
                self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            for k, v in out_hdrs.items():
                self.send_header(k, v)
            self.end_headers()
            if encoded and method != "HEAD":
                self.wfile.write(encoded)

        def do_OPTIONS(self) -> None:
            self._dispatch("OPTIONS")

        def do_GET(self) -> None:
            self._dispatch("GET")

        def do_POST(self) -> None:
            self._dispatch("POST")

    return BazaarSeoHttpHandler


def serve_mcp_http(
    host: str = "0.0.0.0",
    port: int = 8787,
    *,
    endpoint_url: str = DEFAULT_ENDPOINT_URL,
) -> int:
    handler_cls = make_http_handler(endpoint_url=endpoint_url)
    srv = ThreadingHTTPServer((host, port), handler_cls)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0
