"""Explicit remote metadata discovery through the public Crossref REST API."""

import json
import re
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

API = "https://api.crossref.org/works"


def _get(url):
    request = Request(url, headers={"Accept": "application/json", "User-Agent": "ASRH/0.1 research metadata"})
    with urlopen(request, timeout=15) as response:
        data = response.read(2_000_001)
    if len(data) > 2_000_000:
        raise ValueError("Crossref response exceeds the metadata size limit")
    return json.loads(data)["message"]


def _metadata(item):
    return {
        "doi": item["DOI"].lower(), "title": (item.get("title") or [""])[0],
        "type": item.get("type"), "url": item.get("URL"), "source": "Crossref",
        "source_level_support": "unverified",
    }


def search(query, limit):
    if not query.strip() or len(query) > 500 or not 1 <= limit <= 20:
        raise ValueError("Use a query of 1–500 characters and a limit of 1–20")
    params = urlencode({"query.bibliographic": query, "rows": limit})
    data = _get(f"{API}?{params}")
    metadata = (_metadata(item) for item in data["items"] if "DOI" in item)
    records = {item["doi"]: item for item in metadata}
    return {"query": query, "search_provider": "Crossref REST", "records": list(records.values())}


def resolve(doi):
    if not re.fullmatch(r"10\.\d{4,9}/[^\s]{1,220}", doi):
        raise ValueError("Expected a DOI without a URL prefix")
    result = _metadata(_get(f"{API}/{quote(doi, safe='')}"))
    if result["doi"] != doi.lower():
        raise ValueError("Returned DOI differs from the request")
    return result
