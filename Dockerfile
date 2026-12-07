FROM python:3.12-alpine

LABEL io.modelcontextprotocol.server.name="io.github.pjrpjr/bazaar-seo-geo" \
      org.opencontainers.image.source="https://github.com/pjrpjr/bazaar-seo-geo" \
      org.opencontainers.image.description="Zero-dependency SERP, AI-visibility & /compare/* GEO MCP server" \
      org.opencontainers.image.licenses="MIT"

WORKDIR /app
COPY pyproject.toml README.md server.json /app/
COPY bazaar_seo_geo /app/bazaar_seo_geo

RUN pip install --no-cache-dir --no-deps .

ENTRYPOINT ["bazaar-seo-geo", "serve-mcp"]
