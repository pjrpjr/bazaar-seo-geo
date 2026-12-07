"""Permanent TG-008 & SPEC-003 visual, GEO, Schema.org, and sitemap regression guards."""

from __future__ import annotations

import json
from pathlib import Path
import re
import sys
import unittest
import xml.etree.ElementTree as ET

REPO_ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = REPO_ROOT / "docs"

_EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001F9FF"
    "\U0001FA00-\U0001FAFF"
    "\U00002600-\U000027BF"
    "\U0001F1E6-\U0001F1FF"
    "]"
)
_CJK_RE = re.compile(r"[\u4E00-\u9FFF\u3400-\u4DBF\u3000-\u303F\uFF00-\uFFEF]")
_BANNED_JARGON = ("foreman", "wish-machine", "wish machine", "wish90", "omega-cp", "ambition-wilder")
_EXT_ASSET_RE = re.compile(r"<script[^>]+src=[\"']https?://|<link[^>]+rel=[\"']stylesheet[\"'][^>]+href=[\"']https?://", re.I)
_JSONLD_RE = re.compile(r'(?is)<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>')


class TestTG008GeoInvariants(unittest.TestCase):
    def test_all_docs_html_enforce_tg008_and_geo_invariants(self) -> None:
        index_html = DOCS_DIR / "index.html"
        self.assertTrue(index_html.is_file(), "Run compile to generate docs/ before tests")
        compare_htmls = sorted((DOCS_DIR / "compare").glob("*-vs-causal-bazaar.html"))
        self.assertEqual(len(compare_htmls), 11, "Expected 11 generated /compare/* landing pages")

        for html_path in [index_html, *compare_htmls]:
            raw = html_path.read_text(encoding="utf-8")
            size_b = len(raw.encode("utf-8"))
            self.assertLess(size_b, 50_000, f"{html_path.name} exceeded 50KB TG-008 cap: {size_b}B")
            self.assertGreater(size_b, 2_500, f"{html_path.name} unexpectedly tiny: {size_b}B")
            for tok in ("#FBFBF8", "#F3F3EF", "#10110F", "#118453"):
                self.assertIn(tok, raw, f"{html_path.name} missing SPEC-003 palette token {tok}")
            self.assertIsNone(_EMOJI_RE.search(raw), f"{html_path.name} contains raw Emoji")
            self.assertIsNone(_CJK_RE.search(raw), f"{html_path.name} contains CJK characters")
            self.assertIsNone(_EXT_ASSET_RE.search(raw), f"{html_path.name} links external CDN script/stylesheet")
            low = raw.lower()
            for jargon in _BANNED_JARGON:
                self.assertNotIn(jargon, low, f"{html_path.name} leaked internal jargon {jargon!r}")
            blocks = _JSONLD_RE.findall(raw)
            self.assertGreaterEqual(len(blocks), 1, f"{html_path.name} missing Schema.org JSON-LD")
            for blk in blocks:
                json.loads(blk)

    def test_discovery_files_and_ai_crawler_allowances(self) -> None:
        robots = (DOCS_DIR / "robots.txt").read_text(encoding="utf-8")
        for bot in ("GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "PerplexityBot", "Google-Extended"):
            self.assertIn(bot, robots)
        llms = (DOCS_DIR / "llms.txt").read_text(encoding="utf-8")
        self.assertIn("treg-to-vs-causal-bazaar.html", llms)
        root = ET.fromstring((DOCS_DIR / "sitemap.xml").read_text(encoding="utf-8"))
        locs = [el.text for el in root.iter() if el.tag.endswith("loc") and el.text]
        self.assertGreaterEqual(len(locs), 14)


if __name__ == "__main__":
    unittest.main()
