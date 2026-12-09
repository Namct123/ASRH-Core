"""A local catalog with self-contained copies for research workspaces."""

from . import fulltext, research
from .ledger import IntegrityError, digest, encode, writer_lock
from .study import record


KINDS = ("paper", "dataset", "code", "tool")
CATALOG = "library-item"
FILE = "library-file"


def init(ledger):
    with _lock(ledger):
        if ledger.events():
            raise IntegrityError("Create the library in an empty workspace")
        return record(ledger, {
            "kind": "protocol", "actor": "ASRH library", "question": "Local research resource catalog",
            "design": "Append-only catalog of versioned resources", "unit_of_analysis": "Resource version",
            "data_sources": ["Operator-supplied metadata and files"],
            "decision_criteria": ["Keep access terms, origin and provenance with each item."],
            "freeze_points": ["Record the version and file digest when importing."], "resource_library": True,
        })


def _catalog(ledger):
    rows = ledger.events()
    state = ledger.audit(events=rows).get("study_records", {})
    index = {row["digest"]: row for row in rows}
    protocol = state.get("current_protocol")
    if not protocol or ledger.json(index[protocol]["payload"]["artifacts"]["record"]).get("resource_library") is not True:
        raise IntegrityError("Initialize this workspace with library init")
    items = {}
    for item in rows:
        payload = item["payload"]
        if item["kind"] != "study_record" or item["name"] != "evidence" or payload["protocol"] != protocol:
            continue
        doc = ledger.json(payload["artifacts"]["record"])
        if doc.get("research_category") == CATALOG:
            items[item["digest"]] = doc
    return protocol, index, items


def _lock(ledger):
    folder = ledger.root / "library-write"
    folder.mkdir(exist_ok=True)
    return writer_lock(folder)


def _summary(event, doc):
    return {"event": event, **doc["resource"], "file_sha256": doc["file_sha256"]}


def add(ledger, *, kind, title, origin, version, license, actor, note="", path=None):
    resource = {"kind": kind, "title": title, "origin": origin, "version": version,
                "license": license, "imported_by": actor, "note": note}
    if (kind not in KINDS or not all(research._text(value, 500) for key, value in resource.items() if key != "note")
            or not isinstance(note, str) or (note and not research._text(note))):
        raise IntegrityError("Supply a resource kind, title, origin, version, license or access terms, and importer")
    data, extracted = None, None
    if path:
        with path.open("rb") as stream:
            data = stream.read(fulltext.MAX_BYTES + 1)
        if not data or len(data) > fulltext.MAX_BYTES:
            raise IntegrityError("A catalog file must fit within 25 MB")
        if kind == "paper":
            extracted = fulltext.extract(data, path.suffix.lower())
    hash_value = digest(data) if data is not None else None
    with _lock(ledger):
        pr, _, items = _catalog(ledger)
        identity = kind, origin.strip().casefold(), version.strip()
        for event, existing in items.items():
            old = existing["resource"]
            if (old["kind"], old["origin"].strip().casefold(), old["version"].strip()) == identity:
                if existing["file_sha256"] == hash_value and old == resource:
                    return _summary(event, existing)
                raise IntegrityError("This resource version already exists with different content or metadata")
        links = []
        if data is not None:
            original = research._save(ledger, pr, fulltext.ORIGINAL if extracted else FILE,
                                      "Archived resource bytes.", data, actor=actor, filename=path.name,
                                      origin=origin, version=version)
            links.append(research._link(original["digest"], "attachment", "Original"))
        if extracted:
            page_event = research._save(ledger, pr, fulltext.EXTRACT, "Searchable resource pages.",
                                        encode(extracted), links, actor=actor)
            links.append(research._link(page_event["digest"], "attachment", "Extract"))
        item = research._save(ledger, pr, CATALOG, "Versioned library resource.", encode(resource), links,
                               actor=actor, resource=resource, file_sha256=hash_value)
        return {"event": item["digest"], **resource, "file_sha256": hash_value}


def find(ledger, query="", *, kind=None, limit=20):
    if (kind is not None and kind not in KINDS) or not 1 <= limit <= 50 or (query and not research._text(query, 500)):
        raise IntegrityError("Use a supported kind, a bounded query and a page size of 1–50")
    _, _, items = _catalog(ledger)
    terms = research._terms(query)
    if query and not terms:
        raise IntegrityError("Include at least one searchable term")
    matches = []
    for event, doc in items.items():
        meta = doc["resource"]
        score = len(terms & research._terms(" ".join(meta.values())))
        if (not kind or meta["kind"] == kind) and (not terms or score):
            matches.append({**_summary(event, doc), "score": score})
    matches.sort(key=lambda row: (-row["score"], row["title"].casefold(), row["event"]))
    return matches[:limit]


def audit_item(ledger, doc, attachment, index):
    meta = doc.get("resource")
    if not isinstance(meta, dict) or ledger.json(attachment) != meta:
        raise IntegrityError("Catalog metadata differs from its archived resource")
    links = {row["locator"]: row["event"] for row in doc["links"]}
    if (links.keys() not in (set(), {"Original"}, {"Original", "Extract"}) or len(links) != len(doc["links"])
            or any(row["artifact"] != "attachment" for row in doc["links"])):
        raise IntegrityError("Invalid links in a library item")
    original = index.get(links.get("Original"))
    archived_sha = original["payload"]["artifacts"]["attachment"] if original else None
    if archived_sha != doc.get("file_sha256"):
        raise IntegrityError("Catalog file digest does not match its archive")
    extracted = index.get(links.get("Extract"))
    if extracted and (not original or ledger.json(extracted["payload"]["artifacts"]["record"])["links"]
                      != [research._link(original["digest"], "attachment", "Original")]):
        raise IntegrityError("Catalog extract does not match its archived original")
    return doc, original, extracted


def _item(ledger, event):
    _, index, items = _catalog(ledger)
    if event not in items:
        raise IntegrityError("No library item with that digest")
    return audit_item(ledger, items[event], index[event]["payload"]["artifacts"]["attachment"], index)


def show(ledger, event, *, page=None):
    doc, _, extracted = _item(ledger, event)
    result = _summary(event, doc)
    if page is not None:
        if extracted is None:
            raise IntegrityError("This resource has no archived full text")
        result["pages"] = research.show_full_text(ledger, extracted["digest"], page=page)["pages"]
    return result


def use(ledger, target, event):
    if ledger.root == target.root:
        raise IntegrityError("Choose a research workspace distinct from the library")
    doc, original, extracted = _item(ledger, event)
    meta = doc["resource"]
    provenance = {"library_item": event, "library_resource": meta, "library_file_sha256": doc["file_sha256"]}
    if extracted:
        provenance["library_extract_sha256"] = extracted["payload"]["artifacts"]["attachment"]
    with _lock(target):
        protocol, _, index = research._current(target)
        pr = protocol["digest"]
        category = fulltext.EXTRACT if extracted else ("dataset" if original and meta["kind"] == "dataset" else "source-note")
        original_event = None
        for row in index.values():
            payload = row["payload"]
            if row["kind"] != "study_record" or row["name"] != "evidence" or payload["protocol"] != pr:
                continue
            prior = target.json(payload["artifacts"]["record"])
            if prior.get("library_item") != event:
                continue
            if prior.get("research_category") == category:
                return {"event": row["digest"], "category": category, **provenance}
            if prior.get("research_category") == fulltext.ORIGINAL:
                original_event = row["digest"]
        filename, data = meta["title"], encode(meta)
        if original:
            artifacts = original["payload"]["artifacts"]
            filename = ledger.json(artifacts["record"])["filename"]
            data = ledger.get(artifacts["attachment"])
        fields = {"filename": filename, "origin": meta["origin"], "version": meta["version"],
                  "note": (meta["note"] or meta["title"]), **provenance}
        links = []
        if extracted:
            if original_event is None:
                original_event = research._save(target, pr, fulltext.ORIGINAL, "Reused library original.", data,
                                                **fields)["digest"]
            links.append(research._link(original_event, "attachment", "Reused library original"))
            data = ledger.get(provenance["library_extract_sha256"])
        saved = research._save(target, pr, category, "Resource copied from the local library.", data, links, **fields)
        return {"event": saved["digest"], "category": category, **provenance}
