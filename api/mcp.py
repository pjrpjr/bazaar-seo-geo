"""Vercel Python serverless entrypoint exposing Streamable HTTP /mcp + x402."""

from __future__ import annotations

from pathlib import Path
import sys

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from bazaar_seo_geo.http_server import make_http_handler  # noqa: E402

handler = make_http_handler(endpoint_url="https://bazaar-seo-geo.vercel.app/mcp")
