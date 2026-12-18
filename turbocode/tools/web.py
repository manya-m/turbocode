"""Web tools via Firecrawl (only registered when FIRECRAWL_API_KEY is set)."""

import json
import os
import urllib.request

from .base import Tool, truncate


def firecrawl(endpoint: str, payload: dict) -> dict:
    request = urllib.request.Request(
        f"https://api.firecrawl.dev/v2/{endpoint}",
        data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {os.environ['FIRECRAWL_API_KEY']}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=90) as response:
        return json.loads(response.read())


class WebSearch(Tool):
    name = "web_search"
    read_only = True
    description = "Search the web. Returns title, URL and snippet for the top results."
    parameters = {"type": "object", "properties": {
        "query": {"type": "string"}, "limit": {"type": "integer", "description": "Results (default 5, max 10)"},
    }, "required": ["query"]}

    def run(self, args, ctx):
        data = firecrawl("search", {"query": args["query"], "limit": min(int(args.get("limit") or 5), 10)})
        results = data.get("data", {}).get("web", [])
        return "\n\n".join(f"{r.get('title', '')}\n{r['url']}\n{(r.get('description') or '')[:300]}"
                           for r in results) or "No results"


class WebFetch(Tool):
    name = "web_fetch"
    read_only = True
    description = "Fetch a web page as clean markdown (JavaScript-rendered pages work)."
    parameters = {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}

    def run(self, args, ctx):
        data = firecrawl("scrape", {"url": args["url"], "formats": ["markdown"]})
        return truncate(data.get("data", {}).get("markdown") or "(empty page)", ctx, limit=20_000)
