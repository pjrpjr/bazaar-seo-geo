"""Pure Python 3 stdlib CLI & MCP stdio JSON-RPC 2.0 server (`bazaar-seo-geo`)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

from . import __version__
from .engine import (
    ArchiveCacheLite,
    audit_domain_geo,
    compile_geo_site,
    load_default_benchmark_peers,
    run_serp_waterfall,
    scan_competitor_gaps,
)

MCP_PROTOCOL_VERSION = "2024-11-05"

TOOLS: list[dict[str, Any]] = [
    {
        "name": "seo_serp_waterfall",
        "description": "Run multi-source SERP and commercial-intent keyword waterfall (BYOK 0% markup + free OSINT failover + ArchiveCache 10% repeat).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query or commercial keyword seed"},
                "max_results": {"type": "integer", "default": 10},
                "max_keywords": {"type": "integer", "default": 15},
            },
            "required": ["query"],
        },
    },
    {
        "name": "seo_domain_geo_audit",
        "description": "SSRF-hardened technical SEO & AI-visibility audit (robots.txt AI bots, llms.txt, JSON-LD, sitemap /compare, Tranco rank).",
        "inputSchema": {
            "type": "object",
            "properties": {"domain": {"type": "string", "description": "Public domain name (e.g. treg.to)"}},
            "required": ["domain"],
        },
    },
    {
        "name": "seo_competitor_gap_scan",
        "description": "Audit multiple competitor domains and extract prioritized AI-visibility and /compare/* blindspots.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "domains": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
    {
        "name": "seo_compile_compare_pages",
        "description": "Compile sub-50KB zero-CDN /compare/* HTML pages, JSON-LD, llms.txt, robots.txt, and sitemap.xml from live telemetry.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "out_dir": {"type": "string", "description": "Optional directory path to write static GEO bundle"},
                "portal_url": {"type": "string", "default": "https://pjrpjr.github.io/bazaar-seo-geo"},
            },
        },
    },
]


def dispatch_tool(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = dict(arguments or {})
    if name == "seo_serp_waterfall":
        return run_serp_waterfall(
            query=str(args.get("query") or ""),
            max_results=int(args.get("max_results") or 10),
            max_keywords=int(args.get("max_keywords") or 15),
        )
    if name == "seo_domain_geo_audit":
        return audit_domain_geo(str(args.get("domain") or ""))
    if name == "seo_competitor_gap_scan":
        doms = args.get("domains") if isinstance(args.get("domains"), list) else None
        return scan_competitor_gaps([str(d) for d in doms] if doms else None)
    if name == "seo_compile_compare_pages":
        out = args.get("out_dir")
        purl = str(args.get("portal_url") or "https://pjrpjr.github.io/bazaar-seo-geo")
        return compile_geo_site(out_dir=out, portal_url=purl)
    raise ValueError(f"Unknown tool: {name}")


def handle_jsonrpc_message(msg: dict[str, Any]) -> dict[str, Any] | None:
    req_id = msg.get("id")
    method = str(msg.get("method") or "")
    params = msg.get("params") if isinstance(msg.get("params"), dict) else {}

    if method == "notifications/initialized":
        return None
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "bazaar-seo-geo", "version": __version__},
            },
        }
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        tname = str(params.get("name") or "")
        targs = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        try:
            res = dispatch_tool(tname, targs)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}], "isError": not bool(res.get("ok", True))},
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"content": [{"type": "text", "text": json.dumps({"ok": False, "error": str(exc)})}], "isError": True},
            }
    if req_id is None:
        return None
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}


def serve_mcp_stdio() -> int:
    for line in sys.stdin:
        raw = line.strip()
        if not raw:
            continue
        try:
            msg = json.loads(raw)
        except Exception:
            continue
        if isinstance(msg, dict):
            resp = handle_jsonrpc_message(msg)
            if resp is not None:
                sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
                sys.stdout.flush()
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="bazaar-seo-geo CLI & stdio MCP server")
    ap.add_argument("--list-tools", action="store_true", help="Print MCP tools discovery JSON and exit")
    sub = ap.add_subparsers(dest="cmd")

    p_serp = sub.add_parser("serp", help="Run SERP & commercial intent waterfall")
    p_serp.add_argument("--query", required=True)
    p_serp.add_argument("--cache-db", default="")

    p_aud = sub.add_parser("audit", help="Run live domain GEO & AI-visibility audit")
    p_aud.add_argument("--domain", required=True)

    p_scan = sub.add_parser("scan", help="Scan competitor list")
    p_scan.add_argument("--domains", nargs="+", default=None)

    p_cmp = sub.add_parser("compile", help="Compile static TG-008 /compare/* GEO portal")
    p_cmp.add_argument("--input", default="")
    p_cmp.add_argument("--out", required=True)
    p_cmp.add_argument("--portal-url", default="https://pjrpjr.github.io/bazaar-seo-geo")

    p_http = sub.add_parser("serve-http", help="Run Streamable HTTP /mcp + Coinbase x402 v2 Base USDC server")
    p_http.add_argument("--host", default="0.0.0.0")
    p_http.add_argument("--port", type=int, default=int(__import__("os").environ.get("PORT") or 8787))
    p_http.add_argument("--endpoint-url", default="https://bazaar-seo-geo.vercel.app/mcp")

    sub.add_parser("serve-mcp", help="Run stdio JSON-RPC 2.0 MCP server")

    args = ap.parse_args(argv)
    if args.list_tools:
        print(json.dumps({"protocolVersion": MCP_PROTOCOL_VERSION, "tools": TOOLS}, indent=2))
        return 0
    if args.cmd == "serve-mcp":
        return serve_mcp_stdio()
    if args.cmd == "serve-http":
        from .http_server import serve_mcp_http

        return serve_mcp_http(host=args.host, port=args.port, endpoint_url=args.endpoint_url)
    if args.cmd == "serp":
        cache = ArchiveCacheLite(args.cache_db) if args.cache_db else None
        try:
            print(json.dumps(run_serp_waterfall(args.query, cache=cache), indent=2))
        finally:
            if cache is not None:
                cache.close()
        return 0
    if args.cmd == "audit":
        print(json.dumps(audit_domain_geo(args.domain), indent=2))
        return 0
    if args.cmd == "scan":
        print(json.dumps(scan_competitor_gaps(args.domains), indent=2))
        return 0
    if args.cmd == "compile":
        data = json.loads(Path(args.input).read_text(encoding="utf-8")) if args.input else load_default_benchmark_peers()
        print(json.dumps(compile_geo_site(data, out_dir=args.out, portal_url=args.portal_url), indent=2))
        return 0

    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
