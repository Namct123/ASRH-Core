"""Explicit literature discovery and reproducible snapshots of search results."""

import json
import os
import re
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

API = "https://api.crossref.org/works"
OPENALEX_API = "https://api.openalex.org/works"
PROVIDERS = {"crossref": "Crossref REST", "openalex": "OpenAlex REST"}


def _request(url, *, api_key=None):
    request = Request(url, headers={"Accept": "application/json", "User-Agent": "ASRH/0.1 research metadata"})
    if api_key:
        request.add_unredirected_header("Authorization", f"Bearer {api_key}")
    with urlopen(request, timeout=15) as response:
        data = response.read(2_000_001)
    if len(data) > 2_000_000:
        raise ValueError("Response exceeds the metadata size limit")
    return json.loads(data)


def _get(url):
    return _request(url)["message"]


def _metadata(item):
    return {
        "doi": item["DOI"].lower(), "title": (item.get("title") or [""])[0],
        "type": item.get("type"), "url": item.get("URL"), "source": "Crossref",
        "source_level_support": "unverified",
    }


def _validate_search(query, limit):
    if not query.strip() or len(query) > 500 or not 1 <= limit <= 20:
        raise ValueError("Use a query of 1–500 characters and a limit of 1–20")


def _crossref_records(data):
    metadata = (_metadata(item) for item in data["items"] if "DOI" in item)
    records = {item["doi"]: item for item in metadata}
    return list(records.values())


def search(query, limit):
    _validate_search(query, limit)
    params = urlencode({"query.bibliographic": query, "rows": limit})
    data = _get(f"{API}?{params}")
    return {"query": query, "search_provider": "Crossref REST", "records": _crossref_records(data)}


def _openalex_records(data):
    records = {}
    for work in data["results"]:
        work_id = work["id"]
        doi = work.get("doi")
        doi = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", doi.strip(), flags=re.I).lower() if doi else None
        records.setdefault(doi or work_id, {
            "doi": doi, "title": work.get("display_name") or "", "type": work.get("type"),
            "url": work_id, "source": "OpenAlex", "openalex_id": work_id,
            "publication_year": work.get("publication_year"),
            "referenced_works": work.get("referenced_works") or [],
            "cited_by_count": work.get("cited_by_count"), "source_level_support": "unverified",
        })
    return list(records.values())


def search_snapshot(query, limit, provider, *, openalex_filter=None, page=1):
    _validate_search(query, limit)
    if provider not in (*PROVIDERS, "both"):
        raise ValueError("Unknown literature search provider")
    if provider == "crossref" and (openalex_filter is not None or page != 1):
        raise ValueError("--openalex-filter and --page apply to OpenAlex")
    if not 1 <= page or page * limit > 10_000:
        raise ValueError("Use an OpenAlex page with 1 <= page and page * limit <= 10000")
    if openalex_filter is not None and not 1 <= len(openalex_filter.strip()) <= 500:
        raise ValueError("Use an OpenAlex filter of 1–500 characters")

    providers = tuple(PROVIDERS) if provider == "both" else (provider,)
    sources = []
    combined = {}
    for source in providers:
        if source == "crossref":
            endpoint = API
            params = {"query.bibliographic": query, "rows": limit}
        else:
            endpoint = OPENALEX_API
            params = {"search": query, "per_page": limit, "page": page,
                      "select": "id,doi,display_name,type,publication_year,referenced_works,cited_by_count"}
            if openalex_filter is not None:
                params["filter"] = openalex_filter
        entry = {"provider": source, "endpoint": endpoint, "parameters": params}
        sources.append(entry)
        url = f"{endpoint}?{urlencode(params)}"
        try:
            if source == "crossref":
                data = _get(url)
                entry["response"] = data
                records = _crossref_records(data)
                total = data.get("total-results")
                result_page = 1
            else:
                data = _request(url, api_key=os.environ.get("OPENALEX_API_KEY"))
                entry["response"] = data
                records = _openalex_records(data)
                total = data["meta"].get("count")
                result_page = page
        except HTTPError as exc:
            entry.update(status="failed", error="HTTPError", http_status=exc.code)
            continue
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            entry.update(status="failed", error=type(exc).__name__)
            continue

        entry.update(status="complete", records=records, pagination={
            "page": result_page, "page_size": limit, "total": total,
            "more_reported": result_page * limit < total if type(total) is int else None,
        })
        for record in records:
            key = record["doi"] or record["openalex_id"]
            if key not in combined:
                combined[key] = {**record, "sources": [record["source"]]}
            else:
                combined[key]["sources"].append(record["source"])
                combined[key].update({field: record[field] for field in
                                      ("openalex_id", "publication_year", "referenced_works", "cited_by_count")})

    return {"schema_version": 1, "query": query, "limit": limit,
            "search_provider": " + ".join(PROVIDERS[source] for source in providers),
            "providers": sources, "records": list(combined.values())}


def resolve(doi):
    if not re.fullmatch(r"10\.\d{4,9}/[^\s]{1,220}", doi):
        raise ValueError("Expected a DOI without a URL prefix")
    result = _metadata(_get(f"{API}/{quote(doi, safe='')}"))
    if result["doi"] != doi.lower():
        raise ValueError("Returned DOI differs from the request")
    return result


def archive_search(ledger, snapshot, provider, **context):
    """Save the original provider responses and return a compact search receipt."""
    providers = [{key: value for key, value in source.items() if key not in ("response", "records")}
                 for source in snapshot["providers"]]
    failed = sum(source["status"] == "failed" for source in providers)
    status = "complete"
    if failed:
        status = "failed" if failed == len(providers) else "partial"
    with ledger.writer():
        artifact = ledger.object(snapshot)
        event = ledger.append("literature_search", provider, {
            **context, "status": status, "artifacts": {"snapshot": artifact},
        })
    return {**snapshot, "providers": providers, "digest": event, "status": status}
