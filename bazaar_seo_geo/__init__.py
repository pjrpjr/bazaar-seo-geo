"""Zero-dependency SERP, AI-visibility & static /compare/* GEO compiler package."""

__version__ = "1.0.3"

from .engine import (  # noqa: F401
    AI_BOTS,
    ArchiveCacheLite,
    audit_domain_geo,
    compile_geo_site,
    load_default_benchmark_peers,
    run_serp_waterfall,
    scan_competitor_gaps,
)
