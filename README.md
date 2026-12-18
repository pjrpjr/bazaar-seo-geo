# bazaar-seo-geo

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-pjrpjr-bazaar-seo-geo-af2f27d4/badge.svg)](https://www.tensorblock.co/mcp/servers/github-pjrpjr-bazaar-seo-geo-af2f27d4)

Zero-dependency Python 3 stdlib MCP server, CLI, and static GEO comparison compiler for AI search visibility, SERP/keyword waterfalls, and `ArchiveCache` cost reduction.

- **Live GEO Showcase & 11-Peer Benchmarks**: [https://pjrpjr.github.io/bazaar-seo-geo/](https://pjrpjr.github.io/bazaar-seo-geo/)
- **Glama MCP Listing & Inspector**: [![pjrpjr/bazaar-seo-geo MCP server](https://glama.ai/mcp/servers/pjrpjr/bazaar-seo-geo/badges/score.svg)](https://glama.ai/mcp/servers/pjrpjr/bazaar-seo-geo)
- **Stateless `Causal Hand` Monorepo (`SPEC-004`)**: [https://github.com/pjrpjr/causal-bazaar-cards](https://github.com/pjrpjr/causal-bazaar-cards)

## Why It Exists

Conventional SEO & AI-visibility APIs (DataForSEO LLM Mentions at `$0.103/call`, SerpApi, Moz, SE Ranking, Ahrefs, Semrush) stop at raw JSON dumps, charge repeat queries at full price (or bill upstream misses), and leave teams to hand-build `/compare/*` landing pages, `llms.txt`, and JSON-LD schema.

`bazaar-seo-geo` closes the entire loop in pure Python stdlib (`0` third-party dependencies):

1. **Multi-Source SERP & Intent Waterfall (`seo_serp_waterfall`)**:
   - **BYOK 0% Markup**: Uses your own `serper`, `tavily`, or `firecrawl` keys in-memory first (never logged or echoed).
   - **OSINT Failover**: Falls back across Google Suggest, DuckDuckGo Autocomplete, StackExchange, HackerNews Algolia, and GitHub Search with zero API keys required.
   - **Verified-Only Fail-Closed Gate**: Cloudflare/CAPTCHA challenges or empty SERPs return `ok: false` (`$0.00` billed) instead of charging for blocked HTML.
   - **ArchiveCache (`100%` / `10%`)**: SQLite WAL cross-tenant cache cuts repeat query cost by `90%`.
2. **SSRF-Hardened Technical & AI-Visibility Audit (`seo_domain_geo_audit`)**:
   - Inspects `robots.txt` AI crawler rules (`GPTBot`, `OAI-SearchBot`, `ChatGPT-User`, `ClaudeBot`, `PerplexityBot`, `Google-Extended`), `llms.txt`, `sitemap.xml` `/compare` coverage, JSON-LD Rich Results, payload size, and Tranco rank.
3. **Competitor Gap Scanner -> `<50 KB` Static GEO Compiler (`seo_competitor_gap_scan`, `seo_compile_compare_pages`)**:
   - Emits static, zero-CDN, accessible HTML `/compare/<peer>-vs-<brand>.html` pages + `llms.txt` + `llms-full.txt` + `robots.txt` + `sitemap.xml` + `.well-known/mcp.json`, sealed with SHA-256 and RFC 6962 Merkle roots.

## Live Hosted Streamable HTTP MCP + Pay-Per-Call x402 v2 (Base Mainnet USDC, Zero Signup)

- **SERP Waterfall Streamable HTTP MCP**: [`https://bazaar.fastmesh.dev/x402/cards/bazaar_seo_serp_waterfall_pro/mcp`](https://bazaar.fastmesh.dev/x402/cards/bazaar_seo_serp_waterfall_pro/mcp) (`initialize` & `tools/list` free; `tools/call` `$0.015` cold / `$0.0015` repeat ArchiveCache via Coinbase `x402 v2` `PAYMENT-SIGNATURE`, `$0` miss)
- **GEO Dominator Streamable HTTP MCP**: [`https://bazaar.fastmesh.dev/x402/cards/bazaar_seo_geo_dominator_pro/mcp`](https://bazaar.fastmesh.dev/x402/cards/bazaar_seo_geo_dominator_pro/mcp) (`initialize` & `tools/list` free; `tools/call` `$0.120` cold / `$0.012` repeat ArchiveCache via Coinbase `x402 v2` `PAYMENT-SIGNATURE`, `$0` miss)
- **REST x402 Endpoints**: [`https://bazaar.fastmesh.dev/x402/use/bazaar_seo_serp_waterfall_pro`](https://bazaar.fastmesh.dev/x402/use/bazaar_seo_serp_waterfall_pro) and [`https://bazaar.fastmesh.dev/x402/use/bazaar_seo_geo_dominator_pro`](https://bazaar.fastmesh.dev/x402/use/bazaar_seo_geo_dominator_pro)
- **Official MCP Registry**: [`io.github.pjrpjr/bazaar-seo-geo`](https://registry.modelcontextprotocol.io/v0.1/servers/io.github.pjrpjr%2Fbazaar-seo-geo/versions/latest)

```bash
# 1. Discover Streamable HTTP MCP tools cleanly (free HTTP 200)
curl -s -X POST https://bazaar.fastmesh.dev/x402/cards/bazaar_seo_serp_waterfall_pro/mcp \
  -H "Content-Type: application/json" -H "Accept: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}'

# 2. Inspect HTTP 402 price quote & x402 v2 PAYMENT-REQUIRED challenge (no charge)
curl -i -X POST https://bazaar.fastmesh.dev/x402/use/bazaar_seo_serp_waterfall_pro \
  -H "Content-Type: application/json" -d '{"input":{"query":"best serp api"}}'

# 3. Or quote & invoke in 1 command via Causal Bazaar CLI (Base USDC)
bazaar pay bazaar_seo_serp_waterfall_pro --quote
```

## Glama MCP Server & Inspector

Try `bazaar-seo-geo` tools and inspect live metadata on Glama: [https://glama.ai/mcp/servers/pjrpjr/bazaar-seo-geo](https://glama.ai/mcp/servers/pjrpjr/bazaar-seo-geo) or via [Glama MCP Inspector](https://glama.ai/mcp/inspector).

## Quickstart

```bash
# Run via uvx without installing
uvx --from git+https://github.com/pjrpjr/bazaar-seo-geo bazaar-seo-geo --list-tools

# Audit a live domain's AI visibility & technical GEO readiness
uvx --from git+https://github.com/pjrpjr/bazaar-seo-geo bazaar-seo-geo audit --domain treg.to

# Expand commercial intent & developer SERP mentions
uvx --from git+https://github.com/pjrpjr/bazaar-seo-geo bazaar-seo-geo serp --query "best serp api"

# Start stdio JSON-RPC 2.0 MCP server (protocol 2024-11-05)
uvx --from git+https://github.com/pjrpjr/bazaar-seo-geo bazaar-seo-geo serve-mcp

# Or start Streamable HTTP /mcp + Coinbase x402 v2 Base USDC paywall
uvx --from git+https://github.com/pjrpjr/bazaar-seo-geo bazaar-seo-geo serve-http --port 8787
```

## MCP Configuration

```json
{
  "mcpServers": {
    "bazaar-seo-geo": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/pjrpjr/bazaar-seo-geo", "bazaar-seo-geo", "serve-mcp"]
    }
  }
}
```

## License

MIT
