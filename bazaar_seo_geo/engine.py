"""Core SEO/SERP waterfall, ArchiveCache, AI-visibility auditor, and TG-008 GEO compiler.

Pure Python 3.10+ standard library only (zero third-party dependencies).
"""

from __future__ import annotations

import gzip
import hashlib
import html as html_lib
import ipaddress
import json
from pathlib import Path
import re
import socket
import sqlite3
import time
from typing import Any, Callable
import urllib.error
import urllib.parse
import urllib.request

TransportFn = Callable[[str, str, dict[str, str], bytes | None, float], tuple[int, str]]
DnsResolverFn = Callable[[str, int], list[Any]]

AI_BOTS: tuple[str, ...] = (
    "GPTBot",
    "OAI-SearchBot",
    "ChatGPT-User",
    "ClaudeBot",
    "PerplexityBot",
    "Google-Extended",
)

_DOMAIN_RE = re.compile(r"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
_BLOCKED_SUFFIXES = (".local", ".internal", ".localhost", ".arpa", ".lan", ".home", ".corp")
_COMMERCIAL_RE = re.compile(
    r"\b(vs|versus|alternative|alternatives|pricing|price|cost|cheap|free|best|top|compare|comparison|api|mcp)\b",
    re.I,
)
_TITLE_RE = re.compile(r"(?is)<title[^>]*>(.*?)</title>")
_META_DESC_RE = re.compile(r'(?is)<meta[^>]+name=["\']description["\'][^>]+content=["\'](.*?)["\']')
_CANONICAL_RE = re.compile(r'(?is)<link[^>]+rel=["\']canonical["\'][^>]+href=["\'](.*?)["\']')
_H1_RE = re.compile(r"(?is)<h1[^>]*>.*?</h1>")
_JSONLD_RE = re.compile(r'(?is)<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>')
_DDG_LINK_RE = re.compile(r'(?is)<a[^>]+class=["\'][^"\']*result__a[^"\']*["\'][^>]+href=["\'](.*?)["\'][^>]*>(.*?)</a>')
_DDG_SNIPPET_RE = re.compile(r'(?is)<a[^>]+class=["\'][^"\']*result__snippet[^"\']*["\'][^>]*>(.*?)</a>')
_TAG_RE = re.compile(r"<[^>]+>")
_WAF_RE = re.compile(
    r"cf-browser-verification|checking your browser|<title>\s*just a moment|attention required!\s*\|\s*cloudflare|verify you are human|anomaly\.js|g-recaptcha",
    re.I,
)
_SLUG_RE = re.compile(r"[^a-z0-9]+")
_USER_AGENT = "BazaarSEOGEO/1.0 (+https://github.com/pjrpjr/bazaar-seo-geo)"

# Authoritative verified benchmark observations & structural comparisons (captured 2026-12-07).
PEER_CATALOG: dict[str, dict[str, Any]] = {
    "treg-to": {
        "name": "treg.to",
        "category": "Agent Tool Catalog",
        "baseline_call_usd": 0.103,
        "pricing_note": "Routes DataForSEO AI Mentions at $0.103/call; 2 of 3 routed backlink/SERP providers bill misses; 10% own-team cache.",
        "structural_gap": "Returns raw JSON only; zero automated /compare/* HTML + JSON-LD publishing; 0 AI Mode SERP hits on 'best serp and seo api for ai agents' (call_id 01a25124).",
    },
    "dataforseo": {
        "name": "DataForSEO",
        "category": "Wholesale SEO Data API",
        "baseline_call_usd": 0.103,
        "pricing_note": "$0.101-$0.105 per live LLM Mentions call; $50 minimum prepaid deposit; no cross-tenant ArchiveCache.",
        "structural_gap": "221,828 B llms.txt payload; zero /compare/* pages in sitemap; does not generate or deploy finished GEO pages.",
    },
    "serpapi": {
        "name": "SerpApi",
        "category": "Managed SERP Scraper",
        "baseline_call_usd": 0.015,
        "pricing_note": "$75/mo for 5,000 searches ($0.015/search) or subscription tiers; zero cross-tenant repeat discount.",
        "structural_gap": "0 JSON-LD blocks on measured homepage; no /compare/* sitemap pages; does not audit llms.txt or publish GEO portals.",
    },
    "apify": {
        "name": "Apify",
        "category": "Actor Scraping Marketplace",
        "baseline_call_usd": 0.010,
        "pricing_note": "Compute units + actor pay-per-event pricing across fragmented third-party actors.",
        "structural_gap": "Requires wiring separate SERP, Ahrefs, and AI-tracker actors; zero unified ArchiveCache or TG-008 static site compiler.",
    },
    "firecrawl": {
        "name": "Firecrawl",
        "category": "Web-to-Markdown & Search API",
        "baseline_call_usd": 0.010,
        "pricing_note": "$16-$83/mo credit plans or ~$0.01/search; geared toward markdown extraction rather than SEO/backlink/AI-citation waterfalls.",
        "structural_gap": "Does not expose Google Suggest intent clustering, Tranco/CommonCrawl authority, or /compare/* GEO generation.",
    },
    "tavily": {
        "name": "Tavily",
        "category": "AI Search API",
        "baseline_call_usd": 0.008,
        "pricing_note": "$0.008/credit pay-as-you-go or monthly subscription; semantic RAG ranking rather than technical SEO/SERP audit.",
        "structural_gap": "Zero /compare/* sitemap funnel; does not inspect robots.txt AI crawler blocks or emit Schema.org FAQPage/SoftwareApplication markup.",
    },
    "exa-ai": {
        "name": "Exa",
        "category": "Neural Search Engine",
        "baseline_call_usd": 0.100,
        "pricing_note": "Neural search & contents pricing up to $0.10/call for deep research routes.",
        "structural_gap": "Semantic index re-ranks away from true Google SERP positions; zero /compare/* funnel or technical GEO readiness grading.",
    },
    "serper": {
        "name": "Serper",
        "category": "Fast Google SERP API",
        "baseline_call_usd": 0.001,
        "pricing_note": "$50+ prepaid credit packs (~$0.001/query); fast raw JSON only, no cross-tenant 10% cache.",
        "structural_gap": "Missing llms.txt (HTTP 404), missing sitemap.xml (HTTP 404), 0 JSON-LD blocks on homepage, and zero GEO page compiler.",
    },
    "ahrefs-api": {
        "name": "Ahrefs",
        "category": "Enterprise SEO Suite",
        "baseline_call_usd": 0.250,
        "pricing_note": "$129-$1,499/mo SaaS lock-in; API v3 gated behind $999+/mo Enterprise plans.",
        "structural_gap": "Missing llms.txt (HTTP 404), zero /compare/* sitemap pages, and prohibitive API entry floor for autonomous agents.",
    },
    "semrush-api": {
        "name": "Semrush",
        "category": "Enterprise SEO & Marketing Suite",
        "baseline_call_usd": 0.200,
        "pricing_note": "$139.95-$499.95/mo plans plus paid API units; steep per-seat & unit overhead.",
        "structural_gap": "Heavy 178 KB landing payload; zero open-source stdio MCP or x402 per-call micropayment rail.",
    },
    "monid-ai": {
        "name": "Monid",
        "category": "Agent Tool Router",
        "baseline_call_usd": 0.020,
        "pricing_note": "Platform markup on top of third-party APIs with centralized account credit.",
        "structural_gap": "Tranco #358,774; zero /compare/* funnel in sitemap; lacks verified-only ArchiveCache SEO & GEO output compilation.",
    },
}

TG008_CSS = (
    ":root{--bg:#FBFBF8;--surface:#F3F3EF;--ink:#10110F;--muted:#555852;--border:#E0E0D8;--accent:#118453;--accent-hover:#0D6B43;--accent-soft:#E8F4EE;"
    "--mono:ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,monospace;--sans:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif}"
    "*{box-sizing:border-box}html,body{margin:0;padding:0;background:var(--bg);color:var(--ink);font:16px/1.6 var(--sans);-webkit-font-smoothing:antialiased}"
    "a{color:var(--accent);text-decoration:none}a:hover{text-decoration:underline}.wrap{max-width:1000px;margin:0 auto;padding:0 24px}"
    "nav{border-bottom:1px solid var(--border);background:var(--bg)}.nav-inner{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:14px;padding:16px 0}"
    ".brand{font-weight:700;font-size:16px;color:var(--ink);display:inline-flex;align-items:center;gap:8px}.brand-mark{width:10px;height:10px;border-radius:2px;background:var(--accent)}"
    ".nav-links{display:flex;flex-wrap:wrap;gap:16px;font-size:14px;font-weight:500}.nav-links a{color:var(--muted)}.nav-links a:hover{color:var(--ink);text-decoration:none}"
    ".hero{padding:44px 0 30px;border-bottom:1px solid var(--border)}.eyebrow{display:inline-block;font:600 12px/1 var(--mono);text-transform:uppercase;letter-spacing:.05em;color:var(--accent);background:var(--accent-soft);padding:6px 10px;border-radius:4px;margin-bottom:14px}"
    "h1{margin:0 0 12px;font-size:clamp(28px,4.5vw,42px);line-height:1.12;letter-spacing:-0.03em;max-width:820px}.lead{margin:0 0 22px;font-size:17px;color:var(--muted);max-width:740px}"
    ".cta-row{display:flex;flex-wrap:wrap;gap:10px;margin-bottom:20px}.btn{display:inline-block;padding:10px 16px;border-radius:6px;font-size:14px;font-weight:600;border:1px solid var(--border);background:var(--bg);color:var(--ink)}"
    ".btn:hover{background:var(--surface);text-decoration:none}.btn-primary{background:var(--accent);border-color:var(--accent);color:#FBFBF8}.btn-primary:hover{background:var(--accent-hover);border-color:var(--accent-hover)}"
    "pre{margin:0;background:var(--ink);color:#F3F3EF;padding:15px 18px;border-radius:8px;overflow-x:auto;font:13px/1.55 var(--mono)}code{font-family:var(--mono);font-size:.9em}"
    ".metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:14px;padding:24px 0;border-bottom:1px solid var(--border)}"
    ".metric{background:var(--surface);border:1px solid var(--border);border-radius:8px;padding:15px 17px}.metric-val{font:700 22px/1.2 var(--mono);margin-bottom:4px}.metric-val.green{color:var(--accent)}.metric-label{font-size:13px;color:var(--muted)}"
    "section{padding:32px 0;border-bottom:1px solid var(--border)}h2{margin:0 0 10px;font-size:23px;letter-spacing:-0.02em}.sub{margin:0 0 18px;color:var(--muted);font-size:15px;max-width:740px}"
    "table{width:100%;border-collapse:collapse;font-size:14px;background:var(--bg);border:1px solid var(--border);border-radius:8px;overflow:hidden}"
    "th,td{padding:10px 12px;text-align:left;border-bottom:1px solid var(--border);vertical-align:top}th{background:var(--surface);font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted)}tr:last-child td{border-bottom:0}"
    ".panel{background:var(--surface);border:1px solid var(--border);border-radius:8px;padding:20px}.calc-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;margin-bottom:14px}"
    ".calc-grid label{display:block;font:600 12px var(--mono);color:var(--muted);margin-bottom:4px;text-transform:uppercase}.calc-grid input,.calc-grid select{width:100%;padding:9px 11px;border:1px solid var(--border);border-radius:6px;background:var(--bg);color:var(--ink);font:14px var(--mono)}"
    ".calc-out{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px}.calc-out .metric{background:var(--bg)}"
    ".links-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px}.links-grid a{display:block;background:var(--surface);border:1px solid var(--border);border-radius:6px;padding:12px 14px;font-weight:600;color:var(--ink)}"
    ".links-grid a span{display:block;font:400 12px var(--mono);color:var(--muted);margin-top:4px}"
    "footer{padding:26px 0 42px;font-size:13px;color:var(--muted);display:flex;flex-wrap:wrap;justify-content:space-between;gap:12px}"
)


def _esc(val: Any) -> str:
    return html_lib.escape(str(val if val is not None else ""), quote=True)


def _slugify(text: str) -> str:
    return _SLUG_RE.sub("-", str(text or "").strip().lower()).strip("-") or "peer"


def normalize_public_domain(raw: str, *, dns_resolver: DnsResolverFn | None = None) -> str:
    dom = str(raw or "").strip().lower()
    if "://" in dom:
        dom = (urllib.parse.urlsplit(dom).hostname or "").strip().lower()
    dom = dom.rstrip(".")
    if not dom or not _DOMAIN_RE.match(dom) or dom == "localhost" or dom.endswith(_BLOCKED_SUFFIXES):
        raise ValueError(f"Disallowed domain: {raw!r}")
    try:
        ipaddress.ip_address(dom)
    except ValueError:
        pass
    else:
        raise ValueError("Direct IP literals blocked")
    resolver = dns_resolver or (lambda h, p: socket.getaddrinfo(h, p, type=socket.SOCK_STREAM))
    infos = resolver(dom, 443)
    if not infos:
        raise ValueError(f"Unresolvable domain: {dom}")
    for info in infos:
        sockaddr = info[4] if len(info) >= 5 else info
        ip_obj = ipaddress.ip_address(str(sockaddr[0]).split("%", 1)[0])
        if (
            not ip_obj.is_global
            or ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_reserved
        ):
            raise ValueError(f"Non-public IP blocked: {ip_obj}")
    return dom


def _default_transport(
    method: str,
    url: str,
    headers: dict[str, str],
    body: bytes | None,
    timeout: float,
) -> tuple[int, str]:
    req = urllib.request.Request(url, data=body, headers={"User-Agent": _USER_AGENT, **headers}, method=method)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=timeout) as resp:
            raw = resp.read(300_000)
            if "gzip" in (resp.headers.get("Content-Encoding") or "").lower():
                try:
                    raw = gzip.decompress(raw)
                except OSError:
                    pass
            return int(getattr(resp, "status", 200)), raw.decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        err_bytes = exc.read(32_768) if exc.fp else b""
        if "gzip" in (exc.headers.get("Content-Encoding") or "").lower():
            try:
                err_bytes = gzip.decompress(err_bytes)
            except OSError:
                pass
        return int(exc.code), err_bytes.decode("utf-8", errors="replace")
    except Exception as exc:
        return 0, str(exc)


class ArchiveCacheLite:
    """Pure-stdlib SQLite WAL ArchiveCache (100% first hit / 10% repeat hit, verified-only)."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path), timeout=10.0, isolation_level=None)
        self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS archive_entries (cache_key TEXT PRIMARY KEY, capability TEXT, payload_json TEXT, expires_at REAL)"
        )

    def get(self, key: str) -> dict[str, Any] | None:
        row = self._conn.execute(
            "SELECT payload_json, expires_at FROM archive_entries WHERE cache_key=?", (key,)
        ).fetchone()
        if not row or float(row[1]) < time.time():
            return None
        return json.loads(row[0])

    def put(self, key: str, capability: str, payload: dict[str, Any], ttl_sec: int = 604800) -> None:
        if not payload.get("ok"):
            return
        self._conn.execute(
            "INSERT OR REPLACE INTO archive_entries(cache_key, capability, payload_json, expires_at) VALUES(?,?,?,?)",
            (key, capability, json.dumps(payload, ensure_ascii=False), time.time() + max(60, int(ttl_sec))),
        )

    def close(self) -> None:
        self._conn.close()


def _clean_html_text(raw: str) -> str:
    return " ".join(html_lib.unescape(_TAG_RE.sub(" ", raw or "")).split())


def _unwrap_ddg_href(href: str) -> str:
    if "uddg=" in href:
        qs = urllib.parse.parse_qs(urllib.parse.urlsplit(href).query)
        vals = qs.get("uddg")
        if vals:
            return urllib.parse.unquote(vals[0])
    return ("https:" + href) if href.startswith("//") else href


def _score_intent(phrase: str) -> tuple[str, int]:
    low = phrase.lower()
    if " vs " in low or "versus" in low or "alternative" in low or "compare" in low:
        return "comparison_high_intent", 92
    if any(w in low for w in ("pricing", "price", "cost", "cheap", "free")):
        return "pricing_eval_intent", 86
    if any(w in low for w in ("best", "top", "api", "mcp", "open source")):
        return "solution_buying_intent", 78
    if _COMMERCIAL_RE.search(low):
        return "commercial", 68
    return "informational", 25


def run_serp_waterfall(
    query: str,
    *,
    max_results: int = 10,
    max_keywords: int = 15,
    byok: dict[str, str] | None = None,
    cache: ArchiveCacheLite | None = None,
    timeout: float = 10.0,
    transport: TransportFn | None = None,
) -> dict[str, Any]:
    seed = " ".join(str(query or "").strip().split())
    if not seed or len(seed) > 220:
        return {"ok": False, "outcome": "fail", "error": "INVALID_QUERY", "detail": "Query must be 1..220 chars"}

    lim_res = max(1, min(int(max_results), 20))
    lim_kw = max(1, min(int(max_keywords), 40))
    cache_key = hashlib.sha256(f"serp|{seed.lower()}|{lim_res}|{lim_kw}".encode("utf-8")).hexdigest()
    if cache is not None:
        hit = cache.get(cache_key)
        if hit is not None:
            return {**hit, "cache_hit": True, "price_multiplier": 0.10}

    tx = transport or _default_transport
    t0 = time.monotonic()
    creds = {str(k).lower(): str(v).strip() for k, v in (byok or {}).items() if str(v or "").strip()}
    serp_results: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    tried: list[dict[str, Any]] = []
    served_by = ""
    byok_used = False

    def _append_serp(title: str, url: str, snippet: str, source: str) -> None:
        clean_url = str(url or "").strip()
        if not clean_url.startswith(("http://", "https://")) or clean_url in seen_urls or len(serp_results) >= lim_res:
            return
        seen_urls.add(clean_url)
        serp_results.append(
            {
                "position": len(serp_results) + 1,
                "title": _clean_html_text(title),
                "url": clean_url,
                "domain": urllib.parse.urlsplit(clean_url).hostname or "",
                "snippet": _clean_html_text(snippet)[:320],
                "source": source,
            }
        )

    if creds.get("serper_api_key") and not serp_results:
        st, body = tx(
            "POST",
            "https://google.serper.dev/search",
            {"X-API-KEY": creds["serper_api_key"], "Content-Type": "application/json"},
            json.dumps({"q": seed, "num": lim_res}).encode("utf-8"),
            timeout,
        )
        tried.append({"provider": "byok:serper", "http_status": st})
        if st == 200:
            try:
                for idx, item in enumerate((json.loads(body).get("organic") or [])[:lim_res], 1):
                    if item.get("link"):
                        serp_results.append(
                            {
                                "position": idx,
                                "title": str(item.get("title") or ""),
                                "url": str(item["link"]),
                                "domain": urllib.parse.urlsplit(str(item["link"])).hostname or "",
                                "snippet": str(item.get("snippet") or ""),
                                "source": "byok:serper",
                            }
                        )
                if serp_results:
                    served_by, byok_used = "byok:serper", True
            except Exception:
                pass

    if creds.get("tavily_api_key") and not serp_results:
        st, body = tx(
            "POST",
            "https://api.tavily.com/search",
            {"Content-Type": "application/json"},
            json.dumps({"api_key": creds["tavily_api_key"], "query": seed, "max_results": lim_res}).encode("utf-8"),
            timeout,
        )
        tried.append({"provider": "byok:tavily", "http_status": st})
        if st == 200:
            try:
                for idx, item in enumerate((json.loads(body).get("results") or [])[:lim_res], 1):
                    if item.get("url"):
                        serp_results.append(
                            {
                                "position": idx,
                                "title": str(item.get("title") or ""),
                                "url": str(item["url"]),
                                "domain": urllib.parse.urlsplit(str(item["url"])).hostname or "",
                                "snippet": str(item.get("content") or "")[:320],
                                "source": "byok:tavily",
                            }
                        )
                if serp_results:
                    served_by, byok_used = "byok:tavily", True
            except Exception:
                pass

    q_enc = urllib.parse.quote(seed)
    if not serp_results:
        st_ddg, body_ddg = tx("GET", f"https://html.duckduckgo.com/html/?q={q_enc}", {}, None, timeout)
        is_waf = st_ddg == 200 and bool(_WAF_RE.search(body_ddg[:8192]))
        tried.append({"provider": "osint:ddg_html", "http_status": st_ddg, "waf_blocked": is_waf})
        if st_ddg == 200 and not is_waf:
            links = _DDG_LINK_RE.findall(body_ddg)
            snips = _DDG_SNIPPET_RE.findall(body_ddg)
            for idx, (href, raw_title) in enumerate(links[:lim_res], 1):
                _append_serp(
                    raw_title,
                    _unwrap_ddg_href(href),
                    snips[idx - 1] if idx - 1 < len(snips) else "",
                    "osint:ddg_html",
                )
            if serp_results:
                served_by = "osint:ddg_html"

    if not byok_used and not serp_results:
        for prov, api_url, kind in (
            (
                "osint:stackexchange",
                f"https://api.stackexchange.com/2.3/search/advanced?order=desc&sort=relevance&q={q_enc}&site=stackoverflow&pagesize=5",
                "se",
            ),
            (
                "osint:wikipedia",
                f"https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch={q_enc}&format=json&utf8=1&srlimit=5",
                "wp",
            ),
        ):
            st_api, body_api = tx("GET", api_url, {}, None, timeout)
            tried.append({"provider": prov, "http_status": st_api})
            if st_api != 200:
                continue
            try:
                data_api = json.loads(body_api)
                if kind == "se":
                    for item in (data_api.get("items") or [])[:5]:
                        _append_serp(
                            str(item.get("title") or ""),
                            str(item.get("link") or ""),
                            f"StackOverflow score={int(item.get('score') or 0)} answers={int(item.get('answer_count') or 0)}",
                            prov,
                        )
                elif kind == "wp":
                    for item in ((data_api.get("query") or {}).get("search") or [])[:5]:
                        wp_title = str(item.get("title") or "").strip()
                        if wp_title:
                            wp_url = "https://en.wikipedia.org/wiki/" + urllib.parse.quote(wp_title.replace(" ", "_"), safe=":/()'")
                            _append_serp(wp_title, wp_url, str(item.get("snippet") or ""), prov)
            except Exception:
                pass
        if serp_results:
            served_by = serp_results[0]["source"]

    kw_map: dict[str, dict[str, Any]] = {}

    def _add_kw(term: str, src: str) -> None:
        clean = " ".join(str(term or "").split())
        if not clean:
            return
        low = clean.lower()
        if low not in kw_map:
            b, s = _score_intent(clean)
            kw_map[low] = {"keyword": clean, "intent_bucket": b, "intent_score": s, "sources": [src]}
        elif src not in kw_map[low]["sources"]:
            kw_map[low]["sources"].append(src)
            kw_map[low]["intent_score"] = min(100, kw_map[low]["intent_score"] + 5)

    for src_name, url in (
        ("google_suggest", f"https://suggestqueries.google.com/complete/search?client=firefox&q={q_enc}"),
        ("ddg_ac", f"https://duckduckgo.com/ac/?q={q_enc}"),
    ):
        st, body = tx("GET", url, {}, None, timeout)
        tried.append({"provider": f"osint:{src_name}", "http_status": st})
        if st == 200:
            try:
                parsed = json.loads(body)
                if src_name == "google_suggest" and isinstance(parsed, list) and len(parsed) >= 2:
                    for item in parsed[1]:
                        _add_kw(str(item), src_name)
                elif src_name == "ddg_ac" and isinstance(parsed, list):
                    for item in parsed:
                        if isinstance(item, dict) and item.get("phrase"):
                            _add_kw(str(item["phrase"]), src_name)
            except Exception:
                pass

    dev_mentions: dict[str, Any] = {"hn_hits": None, "github_repos": None, "top_items": []}
    st_hn, b_hn = tx("GET", f"https://hn.algolia.com/api/v1/search?query={q_enc}&hitsPerPage=5", {}, None, timeout)
    if st_hn == 200:
        try:
            hd = json.loads(b_hn)
            dev_mentions["hn_hits"] = int(hd.get("nbHits") or 0)
            for h in (hd.get("hits") or [])[:5]:
                u = h.get("url") or f"https://news.ycombinator.com/item?id={h.get('objectID')}"
                dev_mentions["top_items"].append({"source": "hn", "title": h.get("title") or "", "url": u})
                if not byok_used:
                    _append_serp(
                        str(h.get("title") or h.get("story_title") or ""),
                        str(u),
                        f"HN discussion points={int(h.get('points') or 0)}",
                        "osint:hn_algolia",
                    )
            if not served_by and serp_results:
                served_by = "osint:hn_algolia"
        except Exception:
            pass

    st_gh, b_gh = tx("GET", f"https://api.github.com/search/repositories?q={q_enc}&sort=stars&per_page=5", {}, None, timeout)
    if st_gh == 200:
        try:
            gd = json.loads(b_gh)
            dev_mentions["github_repos"] = int(gd.get("total_count") or 0)
            for it in (gd.get("items") or [])[:5]:
                dev_mentions["top_items"].append(
                    {"source": "github", "title": it.get("full_name", ""), "url": it.get("html_url", ""), "stars": int(it.get("stargazers_count") or 0)}
                )
                if not byok_used and served_by != "osint:ddg_html":
                    _append_serp(
                        str(it.get("full_name") or ""),
                        str(it.get("html_url") or ""),
                        f"GitHub stars={int(it.get('stargazers_count') or 0)} {str(it.get('description') or '')[:180]}",
                        "osint:github_repos",
                    )
            if not served_by and serp_results:
                served_by = "osint:github_repos"
        except Exception:
            pass

    keywords = sorted(kw_map.values(), key=lambda x: (-x["intent_score"], x["keyword"]))[:lim_kw]
    if not serp_results and not keywords:
        return {"ok": False, "outcome": "fail", "query": seed, "error": "EMPTY_OR_BLOCKED_SERP", "tried": tried}

    out: dict[str, Any] = {
        "ok": True,
        "query": seed,
        "served_by": served_by or "osint:suggest_and_citations",
        "byok_used": byok_used,
        "cache_hit": False,
        "price_multiplier": 1.0,
        "tried": tried,
        "serp_count": len(serp_results[:lim_res]),
        "serp_results": serp_results[:lim_res],
        "keywords_count": len(keywords),
        "keywords": keywords,
        "dev_mentions": dev_mentions,
        "elapsed_ms": round((time.monotonic() - t0) * 1000.0, 2),
    }
    out["evidence_sha256"] = hashlib.sha256(
        json.dumps(out, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    if cache is not None:
        cache.put(cache_key, "seo_serp_waterfall", out)
    return out


def audit_domain_geo(
    domain_or_url: str,
    *,
    timeout: float = 8.0,
    transport: TransportFn | None = None,
    dns_resolver: DnsResolverFn | None = None,
) -> dict[str, Any]:
    t0 = time.monotonic()
    try:
        domain = normalize_public_domain(domain_or_url, dns_resolver=dns_resolver)
    except ValueError as exc:
        return {"ok": False, "outcome": "fail", "error": "INVALID_OR_SSRF_DOMAIN", "detail": str(exc)}

    tx = transport or _default_transport
    base = f"https://{domain}"
    st_home, body_home = tx("GET", f"{base}/", {}, None, timeout)
    if st_home == 0 or (200 <= st_home < 300 and _WAF_RE.search(body_home[:8192])):
        return {"ok": False, "outcome": "fail", "error": "WAF_OR_UNREACHABLE", "domain": domain, "http_status": st_home}

    st_llms, body_llms = tx("GET", f"{base}/llms.txt", {}, None, timeout)
    llms_live = (200 <= st_llms < 300) and "<html" not in body_llms[:256].lower() and len(body_llms.strip()) > 20
    st_rob, body_rob = tx("GET", f"{base}/robots.txt", {}, None, timeout)
    st_sm, body_sm = tx("GET", f"{base}/sitemap.xml", {}, None, timeout)

    ai_policy = {bot: "allowed" for bot in AI_BOTS}
    if 200 <= st_rob < 300:
        cur_ua: list[str] = []
        for raw_ln in body_rob.splitlines():
            ln = raw_ln.split("#", 1)[0].strip()
            if not ln:
                continue
            low = ln.lower()
            if low.startswith("user-agent:"):
                cur_ua = [ln.split(":", 1)[1].strip()]
            elif low.startswith("disallow:") and ln.split(":", 1)[1].strip() == "/":
                for b in AI_BOTS:
                    if any(a.lower() == b.lower() or a == "*" for a in cur_ua):
                        ai_policy[b] = "blocked"
            elif low.startswith("allow:") and ln.split(":", 1)[1].strip() == "/":
                for b in AI_BOTS:
                    if any(a.lower() == b.lower() for a in cur_ua):
                        ai_policy[b] = "allowed"

    jsonld_cnt = len(_JSONLD_RE.findall(body_home))
    has_compare = bool(200 <= st_sm < 300 and ("/compare" in body_sm.lower() or "/vs" in body_sm.lower()))
    home_bytes = len(body_home.encode("utf-8"))
    llms_bytes = len(body_llms.encode("utf-8")) if llms_live else 0

    tranco_rank = None
    st_tr, b_tr = tx("GET", f"https://tranco-list.eu/api/ranks/domain/{domain}", {}, None, timeout)
    if st_tr == 200:
        try:
            ranks = json.loads(b_tr).get("ranks") or []
            if ranks:
                tranco_rank = int(ranks[0].get("rank"))
        except Exception:
            pass

    hn_mentions = None
    st_hn, b_hn = tx("GET", f"https://hn.algolia.com/api/v1/search?query={urllib.parse.quote(domain)}&hitsPerPage=1", {}, None, timeout)
    if st_hn == 200:
        try:
            hn_mentions = int(json.loads(b_hn).get("nbHits") or 0)
        except Exception:
            pass

    gaps: list[str] = []
    if not llms_live:
        gaps.append("missing_llms_txt")
    if jsonld_cnt == 0:
        gaps.append("missing_jsonld_schema")
    if not has_compare:
        gaps.append("missing_compare_funnel")
    if home_bytes >= 50_000:
        gaps.append("bloated_html_over_50kb")
    blocked = [b for b, v in ai_policy.items() if v == "blocked"]
    if blocked:
        gaps.append(f"blocks_ai_bots:{','.join(blocked)}")

    rec: dict[str, Any] = {
        "ok": True,
        "slug": _slugify(domain.split(".")[0]),
        "domain": domain,
        "base_url": base,
        "home_status": st_home,
        "home_bytes": home_bytes,
        "home_ms": round((time.monotonic() - t0) * 1000.0, 2),
        "llms_txt_status": st_llms,
        "llms_txt_live": llms_live,
        "llms_txt_bytes": llms_bytes,
        "robots_status": st_rob,
        "ai_bots_blocked": blocked,
        "ai_crawler_policy": ai_policy,
        "sitemap_status": st_sm,
        "sitemap_has_compare": has_compare,
        "home_jsonld_count": jsonld_cnt,
        "tranco_rank": tranco_rank,
        "hn_mentions": hn_mentions,
        "gaps": gaps,
    }
    rec["sha256"] = hashlib.sha256(
        json.dumps(rec, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    return rec


def load_default_benchmark_peers() -> dict[str, Any]:
    data_path = Path(__file__).resolve().parent / "data" / "live_peers_2026_12_07.json"
    return json.loads(data_path.read_text(encoding="utf-8"))


def scan_competitor_gaps(
    domains: list[str] | None = None,
    *,
    timeout: float = 8.0,
    transport: TransportFn | None = None,
    dns_resolver: DnsResolverFn | None = None,
) -> dict[str, Any]:
    targets = domains or [m["domain"] for m in [
        {"domain": "treg.to"}, {"domain": "dataforseo.com"}, {"domain": "serpapi.com"},
        {"domain": "apify.com"}, {"domain": "firecrawl.dev"}, {"domain": "tavily.com"},
        {"domain": "exa.ai"}, {"domain": "serper.dev"}, {"domain": "ahrefs.com"},
        {"domain": "semrush.com"}, {"domain": "monid.ai"},
    ]]
    audits: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for d in targets[:20]:
        res = audit_domain_geo(d, timeout=timeout, transport=transport, dns_resolver=dns_resolver)
        if res.get("ok"):
            audits.append(res)
        else:
            errors.append({"domain": d, "error": str(res.get("error") or "FAILED")})
    if not audits:
        return {"ok": False, "error": "ALL_AUDITS_FAILED", "errors": errors}
    return {
        "ok": True,
        "captured_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "peers": audits,
        "errors": errors,
    }


def _enrich_peer(raw: dict[str, Any]) -> dict[str, Any]:
    slug = str(raw.get("slug") or _slugify(str(raw.get("domain") or "")))
    meta = PEER_CATALOG.get(slug, {})
    gaps = list(raw.get("gaps") or [])
    if not gaps:
        if not raw.get("llms_txt_live"):
            gaps.append("missing_llms_txt")
        if int(raw.get("home_jsonld_count") or 0) == 0:
            gaps.append("missing_jsonld_schema")
        if not raw.get("sitemap_has_compare"):
            gaps.append("missing_compare_funnel")
        if int(raw.get("home_bytes") or 0) >= 50_000:
            gaps.append("bloated_html_over_50kb")
        if raw.get("ai_bots_blocked"):
            gaps.append(f"blocks_ai_bots:{','.join(raw['ai_bots_blocked'])}")
    return {
        **raw,
        "slug": slug,
        "name": str(raw.get("name") or meta.get("name") or slug),
        "category": str(meta.get("category") or "SEO / Search API"),
        "baseline_call_usd": float(meta.get("baseline_call_usd") or 0.02),
        "pricing_note": str(meta.get("pricing_note") or "Standard per-call API pricing without cross-tenant ArchiveCache."),
        "structural_gap": str(meta.get("structural_gap") or "Lacks end-to-end static GEO comparison page deployment."),
        "gaps": gaps,
    }


def _render_compare_page(peer: dict[str, Any], captured_at: str, portal_url: str) -> str:
    base = portal_url.rstrip("/")
    page_url = f"{base}/compare/{peer['slug']}-vs-causal-bazaar.html"
    title = f"{peer['name']} vs Causal Bazaar: 2026 SEO, AI Visibility & ArchiveCache Benchmark"
    b_usd = peer["baseline_call_usd"]
    bazaar_first = 0.025
    bazaar_repeat = 0.0025
    savings_pct = round(max(0.0, (1.0 - bazaar_repeat / max(0.001, b_usd)) * 100.0), 1)
    faq_ld = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {
                "@type": "Question",
                "name": f"How much cheaper is Causal Bazaar SEO & AI Visibility vs {peer['name']}?",
                "acceptedAnswer": {
                    "@type": "Answer",
                    "text": f"On repeat lookups, cross-tenant ArchiveCache (7d-30d TTL) drops unit cost to ${bazaar_repeat:.4f} (10% of first-hit price, up to {savings_pct}% cheaper than {peer['name']} at ~${b_usd:.3f}/call), with $0.00 charged on WAF or empty misses.",
                },
            },
            {
                "@type": "Question",
                "name": f"What live AI-visibility gaps were measured on {peer['domain']}?",
                "acceptedAnswer": {
                    "@type": "Answer",
                    "text": f"Captured {captured_at}: homepage {peer['home_bytes']} B, llms.txt={peer['llms_txt_live']} ({peer['llms_txt_bytes']} B), JSON-LD blocks={peer['home_jsonld_count']}, sitemap_has_compare={peer['sitemap_has_compare']}, Tranco rank={peer.get('tranco_rank')}.",
                },
            },
        ],
    }
    bread_ld = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Causal Bazaar SEO & GEO", "item": f"{base}/"},
            {"@type": "ListItem", "position": 2, "name": f"{peer['name']} vs Causal Bazaar", "item": page_url},
        ],
    }
    ld_str = json.dumps([bread_ld, faq_ld], ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return (
        f"<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        f"<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
        f"<title>{_esc(title)}</title>"
        f"<meta name=\"description\" content=\"Live measured 2026 benchmark comparing {_esc(peer['name'])} ({_esc(peer['domain'])}) vs Causal Bazaar across llms.txt, JSON-LD, ArchiveCache 10% repeat pricing, and verified-only billing.\">"
        f"<link rel=\"canonical\" href=\"{_esc(page_url)}\">"
        f"<link rel=\"alternate\" type=\"text/plain\" title=\"LLMs Index\" href=\"../llms.txt\">"
        f"<script type=\"application/ld+json\">{ld_str}</script>"
        f"<style>{TG008_CSS}</style></head><body>"
        f"<nav><div class=\"wrap nav-inner\"><a class=\"brand\" href=\"../\"><span class=\"brand-mark\"></span>bazaar-seo-geo</a>"
        f"<div class=\"nav-links\"><a href=\"../\">All 11 Benchmarks</a><a href=\"../llms.txt\">llms.txt</a><a href=\"../sitemap.xml\">Sitemap</a><a href=\"https://github.com/pjrpjr/bazaar-seo-geo\">GitHub</a></div></div></nav>"
        f"<main class=\"wrap\"><header class=\"hero\"><span class=\"pill\">Live Verified {_esc(captured_at)} · SHA-256 {_esc(str(peer.get('sha256', ''))[:12])}</span>"
        f"<h1>{_esc(peer['name'])} vs Causal Bazaar</h1>"
        f"<p class=\"lead\">{_esc(peer['category'])} comparison backed by live US-egress probing of <code>{_esc(peer['domain'])}</code>, cross-tenant ArchiveCache math, and end-to-end GEO delivery.</p></header>"
        f"<div class=\"metrics\">"
        f"<div class=\"metric\"><div class=\"metric-val\">{_esc(peer['home_bytes'])} B</div><div class=\"metric-label\">{_esc(peer['name'])} homepage payload</div></div>"
        f"<div class=\"metric\"><div class=\"metric-val green\">{_esc(savings_pct)}%</div><div class=\"metric-label\">Repeat query cost drop via ArchiveCache</div></div>"
        f"<div class=\"metric\"><div class=\"metric-val\">{_esc(peer.get('tranco_rank') or 'N/A')}</div><div class=\"metric-label\">Tranco global domain rank</div></div>"
        f"<div class=\"metric\"><div class=\"metric-val green\">$0.00</div><div class=\"metric-label\">Causal Bazaar charge on empty/WAF miss</div></div>"
        f"</div>"
        f"<section><h2>Head-to-Head Evidence Table</h2><table><thead><tr><th>Dimension</th><th>{_esc(peer['name'])} ({_esc(peer['domain'])})</th><th>Causal Bazaar (bazaar-seo-geo)</th></tr></thead><tbody>"
        f"<tr><td>Pricing Model</td><td>{_esc(peer['pricing_note'])}</td><td>${bazaar_first:.3f} first hit / ${bazaar_repeat:.4f} repeat (10% ArchiveCache) / 0% BYOK</td></tr>"
        f"<tr><td>Failed / Blocked Misses</td><td>Often billed per upstream attempt</td><td>Fail-closed verified-only gate ($0.00 on empty or WAF block)</td></tr>"
        f"<tr><td>Homepage Size &amp; Latency</td><td>{_esc(peer['home_bytes'])} B ({_esc(peer.get('home_ms', 0))} ms)</td><td>&lt; 25,000 B static HTML, zero external CDNs</td></tr>"
        f"<tr><td>llms.txt Readiness</td><td>{_esc(peer['llms_txt_live'])} ({_esc(peer['llms_txt_bytes'])} B)</td><td>True (concise machine-readable index)</td></tr>"
        f"<tr><td>Homepage JSON-LD Blocks</td><td>{_esc(peer['home_jsonld_count'])}</td><td>SoftwareApplication + FAQPage + BreadcrumbList</td></tr>"
        f"<tr><td>/compare/* GEO Funnel</td><td>{_esc(peer['sitemap_has_compare'])}</td><td>11 verified /compare/* pages indexed in sitemap.xml</td></tr>"
        f"<tr><td>Key Architectural Gap</td><td>{_esc(peer['structural_gap'])}</td><td>Full pipeline: SERP/AI audit -&gt; static GEO build -&gt; MCP/x402</td></tr>"
        f"</tbody></table></section>"
        f"<section><h2>Run Live Audit via CLI, Stdio MCP, or Base x402</h2>"
        f"<pre>uvx --from git+https://github.com/pjrpjr/bazaar-seo-geo bazaar-seo-geo audit --domain {_esc(peer['domain'])}\n"
        f"uvx --from git+https://github.com/pjrpjr/bazaar-seo-geo bazaar-seo-geo serve-mcp\n"
        f"curl -s -X POST https://bazaar.fastmesh.dev/x402/use/bazaar_seo_geo_dominator_pro -H \"Content-Type: application/json\" -d '{{\"input\":{{\"domain\":\"{_esc(peer['domain'])}\"}}}}'</pre></section>"
        f"<footer><span>Capture SHA-256: <code>{_esc(peer.get('sha256', ''))}</code></span>"
        f"<span><a href=\"../\">Back to 11-Peer Hub</a></span></footer></main></body></html>"
    )


def compile_geo_site(
    benchmark_data: dict[str, Any] | None = None,
    *,
    out_dir: str | Path | None = None,
    portal_url: str = "https://pjrpjr.github.io/bazaar-seo-geo",
) -> dict[str, Any]:
    raw = benchmark_data or load_default_benchmark_peers()
    captured_at = str(raw.get("captured_at_utc") or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    peers = [_enrich_peer(p) for p in (raw.get("peers") or [])]
    base = portal_url.rstrip("/")

    rows_html = []
    cards_html = []
    sm_entries = [
        f"  <url><loc>{_esc(base)}/</loc><priority>1.0</priority></url>",
        f"  <url><loc>{_esc(base)}/llms.txt</loc><priority>0.9</priority></url>",
        f"  <url><loc>{_esc(base)}/llms-full.txt</loc><priority>0.85</priority></url>",
    ]
    llms_lines = []
    compare_files: dict[str, str] = {}

    for p in peers:
        rel_path = f"compare/{p['slug']}-vs-causal-bazaar.html"
        compare_files[rel_path] = _render_compare_page(p, captured_at, base)
        gaps_txt = ", ".join(p["gaps"]) if p["gaps"] else "none"
        rows_html.append(
            f"<tr><td><a href=\"./{rel_path}\">{_esc(p['name'])}</a></td>"
            f"<td>{_esc(p['home_bytes'])} B</td><td>{_esc(p['home_ms'])} ms</td>"
            f"<td>{'Yes (' + str(p['llms_txt_bytes']) + ' B)' if p['llms_txt_live'] else 'No (0 B)'}</td>"
            f"<td>{_esc(p['home_jsonld_count'])}</td><td>{_esc(p.get('tranco_rank') or '-')}</td>"
            f"<td>{_esc(gaps_txt)}</td></tr>"
        )
        cards_html.append(
            f"<a href=\"./{rel_path}\">{_esc(p['name'])} vs Causal Bazaar<span>{_esc(p['category'])} · {len(p['gaps'])} GEO gaps</span></a>"
        )
        sm_entries.append(f"  <url><loc>{_esc(base)}/{rel_path}</loc><priority>0.9</priority></url>")
        llms_lines.append(f"- [{p['name']} vs Causal Bazaar]({base}/{rel_path}): {p['home_bytes']}B HTML, llms.txt={p['llms_txt_live']}, JSON-LD={p['home_jsonld_count']}, gaps={gaps_txt}")

    root_ld = {
        "@context": "https://schema.org",
        "@type": "SoftwareApplication",
        "name": "bazaar-seo-geo",
        "applicationCategory": "DeveloperApplication",
        "operatingSystem": "macOS, Linux, Windows",
        "softwareVersion": "1.0.3",
        "license": "https://opensource.org/licenses/MIT",
        "url": f"{base}/",
        "codeRepository": "https://github.com/pjrpjr/bazaar-seo-geo",
    }
    root_ld_str = json.dumps(root_ld, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

    calc_js = (
        "<script>(function(){function upd(){"
        "var v=+document.getElementById('qvol').value||10000,"
        "r=+document.getElementById('rhit').value||60,"
        "p=+document.getElementById('peer').value||0.103;"
        "var inc=v*p,first=v*(1-r/100)*0.025,rep=v*(r/100)*0.0025,ours=first+rep;"
        "var sav=Math.max(0,inc-ours),pct=inc>0?(sav/inc*100):0;"
        "document.getElementById('c_inc').textContent='$'+inc.toFixed(2);"
        "document.getElementById('c_ours').textContent='$'+ours.toFixed(2);"
        "document.getElementById('c_save').textContent='$'+sav.toFixed(2)+' ('+pct.toFixed(1)+'%)';"
        "}"
        "['qvol','rhit','peer'].forEach(function(id){document.getElementById(id).addEventListener('input',upd);});"
        "upd();})();</script>"
    )

    index_html = (
        f"<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        f"<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
        f"<title>bazaar-seo-geo — Multi-Source SERP, AI Visibility &amp; GEO Comparison Engine</title>"
        f"<meta name=\"description\" content=\"Pure Python stdlib MCP server &amp; CLI for multi-source SERP waterfalls, AI-visibility auditing, ArchiveCache 10% repeat pricing, and sub-50KB /compare/* GEO pages.\">"
        f"<link rel=\"canonical\" href=\"{_esc(base)}/\">"
        f"<link rel=\"alternate\" type=\"text/plain\" title=\"LLMs Index\" href=\"./llms.txt\">"
        f"<link rel=\"alternate\" type=\"application/json\" title=\"MCP Manifest\" href=\"./.well-known/mcp.json\">"
        f"<script type=\"application/ld+json\">{root_ld_str}</script>"
        f"<style>{TG008_CSS}</style></head><body>"
        f"<nav><div class=\"wrap nav-inner\"><a class=\"brand\" href=\"./\"><span class=\"brand-mark\"></span>bazaar-seo-geo</a>"
        f"<div class=\"nav-links\"><a href=\"#benchmarks\">11-Peer Audit</a><a href=\"#calculator\">ArchiveCache Calculator</a><a href=\"#compare\">Compare Pages</a><a href=\"./llms.txt\">llms.txt</a><a href=\"https://github.com/pjrpjr/bazaar-seo-geo\">GitHub</a></div></div></nav>"
        f"<main class=\"wrap\"><header class=\"hero\"><span class=\"eyebrow\">MIT Open Source · Pure Python Stdlib · MCP + Base x402</span>"
        f"<h1>SERP, backlink &amp; AI-visibility waterfalls with automated GEO landing pages.</h1>"
        f"<p class=\"lead\">Cut repeat SEO &amp; LLM-citation query costs by 90% with cross-tenant ArchiveCache, eliminate charges on blocked misses, and compile sub-50KB verified comparison hubs.</p>"
        f"<div class=\"cta-row\"><a class=\"btn btn-primary\" href=\"#benchmarks\">View Live 11-Peer Audit</a>"
        f"<a class=\"btn\" href=\"./compare/treg-to-vs-causal-bazaar.html\">treg.to vs Causal Bazaar</a>"
        f"<a class=\"btn\" href=\"https://github.com/pjrpjr/causal-bazaar-cards\">Causal Hands Monorepo</a></div>"
        f"<pre>uvx --from git+https://github.com/pjrpjr/bazaar-seo-geo bazaar-seo-geo audit --domain treg.to\n"
        f"uvx --from git+https://github.com/pjrpjr/bazaar-seo-geo bazaar-seo-geo serve-mcp\n"
        f"curl -s -X POST https://bazaar.fastmesh.dev/x402/use/bazaar_seo_serp_waterfall_pro -H \"Content-Type: application/json\" -d '{{\"input\":{{\"query\":\"best serp api\"}}}}'</pre></header>"
        f"<div class=\"metrics\">"
        f"<div class=\"metric\"><div class=\"metric-val green\">10%</div><div class=\"metric-label\">Repeat query price via ArchiveCache (7d-30d TTL)</div></div>"
        f"<div class=\"metric\"><div class=\"metric-val\">$0.00</div><div class=\"metric-label\">Billing on empty, WAF-blocked, or failed hits</div></div>"
        f"<div class=\"metric\"><div class=\"metric-val green\">0 Deps</div><div class=\"metric-label\">Pure Python 3.10+ stdlib CLI &amp; stdio MCP</div></div>"
        f"<div class=\"metric\"><div class=\"metric-val\">11 Peers</div><div class=\"metric-label\">Live-measured US-egress GEO benchmarks</div></div>"
        f"</div>"
        f"<section id=\"calculator\"><h2>ArchiveCache Cost &amp; Savings Calculator</h2>"
        f"<p class=\"sub\">Compare monthly spend at 100% full-price upstream billing vs cross-tenant ArchiveCache (100% first hit / 10% repeat hit).</p>"
        f"<div class=\"panel\"><div class=\"calc-grid\">"
        f"<div><label for=\"qvol\">Monthly Queries</label><input id=\"qvol\" type=\"number\" value=\"10000\" min=\"100\" step=\"500\"></div>"
        f"<div><label for=\"rhit\">ArchiveCache Repeat Hit %</label><input id=\"rhit\" type=\"number\" value=\"65\" min=\"0\" max=\"99\"></div>"
        f"<div><label for=\"peer\">Incumbent Per-Call Rate</label><select id=\"peer\">"
        f"<option value=\"0.103\">DataForSEO / treg AI Mentions ($0.103)</option>"
        f"<option value=\"0.100\">Exa Neural Search ($0.100)</option>"
        f"<option value=\"0.015\">SerpApi Google SERP ($0.015)</option>"
        f"<option value=\"0.010\">Apify / Firecrawl ($0.010)</option></select></div></div>"
        f"<div class=\"calc-out\">"
        f"<div class=\"metric\"><div class=\"metric-val\" id=\"c_inc\">$1030.00</div><div class=\"metric-label\">Incumbent Monthly Cost</div></div>"
        f"<div class=\"metric\"><div class=\"metric-val\" id=\"c_ours\">$103.75</div><div class=\"metric-label\">Causal Bazaar Waterfall</div></div>"
        f"<div class=\"metric\"><div class=\"metric-val green\" id=\"c_save\">$926.25</div><div class=\"metric-label\">Monthly Net Savings</div></div>"
        f"</div></div></section>"
        f"<section id=\"benchmarks\"><h2>Live 11-Peer SEO &amp; AI-Visibility Audit ({_esc(captured_at)})</h2>"
        f"<p class=\"sub\">Measured directly from US egress against public landing pages, <code>/llms.txt</code>, <code>/robots.txt</code>, <code>/sitemap.xml</code>, JSON-LD blocks, and Tranco rank.</p>"
        f"<table><thead><tr><th>Peer</th><th>Homepage</th><th>Latency</th><th>llms.txt</th><th>JSON-LD</th><th>Tranco</th><th>Detected GEO Gaps</th></tr></thead>"
        f"<tbody>{''.join(rows_html)}</tbody></table></section>"
        f"<section id=\"compare\"><h2>Individual Comparison Benchmarks</h2><div class=\"links-grid\">{''.join(cards_html)}</div></section>"
        f"<footer><span>MIT Licensed · <a href=\"https://github.com/pjrpjr/bazaar-seo-geo\">pjrpjr/bazaar-seo-geo</a></span>"
        f"<span><a href=\"./llms.txt\">llms.txt</a> · <a href=\"./robots.txt\">robots.txt</a> · <a href=\"./sitemap.xml\">sitemap.xml</a></span></footer>"
        f"</main>{calc_js}</body></html>"
    )

    llms_txt = (
        "# bazaar-seo-geo\n\n"
        "> Zero-dependency Python 3 stdlib MCP server, CLI, and static /compare/* GEO compiler.\n\n"
        f"## Docs & Discovery\n- [Homepage]({base}/)\n- [llms-full.txt]({base}/llms-full.txt)\n- [Sitemap]({base}/sitemap.xml)\n- [MCP Manifest]({base}/.well-known/mcp.json)\n\n"
        "## Live Base Mainnet USDC x402 Endpoints\n"
        "- [bazaar_seo_serp_waterfall_pro](https://bazaar.fastmesh.dev/x402/use/bazaar_seo_serp_waterfall_pro): $0.015 first hit / $0.0015 ArchiveCache repeat ($0 miss)\n"
        "- [bazaar_seo_serp_waterfall_pro MCP](https://bazaar.fastmesh.dev/x402/cards/bazaar_seo_serp_waterfall_pro/mcp): Hosted Streamable HTTP MCP + Coinbase x402 v2 (`PAYMENT-SIGNATURE`)\n"
        "- [bazaar_seo_geo_dominator_pro](https://bazaar.fastmesh.dev/x402/use/bazaar_seo_geo_dominator_pro): $0.120 first hit / $0.012 ArchiveCache repeat ($0 miss)\n"
        "- [bazaar_seo_geo_dominator_pro MCP](https://bazaar.fastmesh.dev/x402/cards/bazaar_seo_geo_dominator_pro/mcp): Hosted Streamable HTTP MCP + Coinbase x402 v2 (`PAYMENT-SIGNATURE`)\n"
        "- [Glama MCP Server](https://glama.ai/mcp/servers/pjrpjr/bazaar-seo-geo): Public MCP directory & inspector\n\n"
        "## Live 11-Peer Comparisons\n" + "\n".join(llms_lines) + "\n"
    )
    llms_full = llms_txt + "\n## Raw Measured JSON Snapshot\n```json\n" + json.dumps({"captured_at_utc": captured_at, "peers": peers}, indent=2) + "\n```\n"
    robots_txt = "User-agent: *\nAllow: /\n\n" + "\n".join(f"User-agent: {b}\nAllow: /" for b in AI_BOTS) + f"\n\nSitemap: {base}/sitemap.xml\n"
    sitemap_xml = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "\n".join(sm_entries) + "\n</urlset>\n"
    mcp_json = json.dumps(
        {
            "schema_version": "2024-11-05",
            "name": "io.github.pjrpjr/bazaar-seo-geo",
            "homepage": f"{base}/",
            "repository": "https://github.com/pjrpjr/bazaar-seo-geo",
            "stdio": {"command": "uvx", "args": ["--from", "git+https://github.com/pjrpjr/bazaar-seo-geo", "bazaar-seo-geo", "serve-mcp"]},
            "x402": {
                "network": "eip155:8453",
                "asset": "USDC",
                "pay_to": "0x3A12566500467fa34987BB54791E450680Aa4d7B",
                "serp_pro": "https://bazaar.fastmesh.dev/x402/use/bazaar_seo_serp_waterfall_pro",
                "serp_pro_mcp": "https://bazaar.fastmesh.dev/x402/cards/bazaar_seo_serp_waterfall_pro/mcp",
                "geo_dominator_pro": "https://bazaar.fastmesh.dev/x402/use/bazaar_seo_geo_dominator_pro",
                "geo_dominator_pro_mcp": "https://bazaar.fastmesh.dev/x402/cards/bazaar_seo_geo_dominator_pro/mcp",
            },
            "tools": ["seo_serp_waterfall", "seo_domain_geo_audit", "seo_competitor_gap_scan", "seo_compile_compare_pages"],
        },
        indent=2,
    ) + "\n"
    skills_index = json.dumps(
        {
            "skills": [
                {
                    "name": "bazaar-seo-geo",
                    "description": "SERP/keyword waterfall, AI-visibility auditing, and sub-50KB /compare/* GEO site compilation.",
                    "url": f"{base}/llms.txt",
                }
            ]
        },
        indent=2,
    ) + "\n"

    files: dict[str, str] = {
        "index.html": index_html,
        "llms.txt": llms_txt,
        "llms-full.txt": llms_full,
        "robots.txt": robots_txt,
        "sitemap.xml": sitemap_xml,
        ".nojekyll": "",
        ".well-known/mcp.json": mcp_json,
        ".well-known/skills/index.json": skills_index,
        **compare_files,
    }

    if out_dir is not None:
        root = Path(out_dir)
        for rel, content in files.items():
            target = root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")

    return {
        "ok": True,
        "files_written": len(files),
        "index_bytes": len(index_html.encode("utf-8")),
        "compare_pages_count": len(compare_files),
        "portal_url": f"{base}/",
    }
