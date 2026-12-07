"""Archive source bytes and retrieve stable passages without network access."""

from io import BytesIO
import re
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .ledger import IntegrityError, encode
from .study import _is_record, _text


ORIGINAL = "full-text-original"
EXTRACT = "full-text-extract"
MAX_BYTES = 25_000_000


def compact(text):
    return " ".join(text.split())


def _public_url(url):
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username is not None
            or parsed.query or parsed.fragment):
        raise IntegrityError("Provide a direct HTTPS source URL without credentials, query or fragment")
    return parsed


class _HTTPSRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _public_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url):
    _public_url(url)
    opener = build_opener(_HTTPSRedirect())
    with opener.open(Request(url, headers={"Accept": "application/pdf"}), timeout=25) as response:
        final_url = response.geturl()
        _public_url(final_url)
        data = response.read(MAX_BYTES + 1)
    if not data.startswith(b"%PDF-"):
        raise IntegrityError("The URL did not return a PDF. Import a local UTF-8 copy if appropriate.")
    return final_url, data


def extract(data, suffix):
    if suffix == ".pdf" and data.startswith(b"%PDF-"):
        try:
            from pypdf import PdfReader, __version__
        except ImportError as exc:
            raise IntegrityError("PDF import requires pypdf. UTF-8 text import uses the standard library.") from exc
        try:
            reader = PdfReader(BytesIO(data))
            if reader.is_encrypted or len(reader.pages) > 1000:
                raise IntegrityError("Use an unencrypted PDF of up to 1000 pages")
            pages = [page.extract_text() or "" for page in reader.pages]
        except Exception as exc:
            if isinstance(exc, IntegrityError):
                raise
            raise IntegrityError("Unable to extract PDF text") from exc
        extractor = f"pypdf {__version__}"
    elif suffix in (".txt", ".md"):
        pages, extractor = re.split(r"\f", data.decode("utf-8-sig")), "utf-8/form-feed"
    else:
        raise IntegrityError("Use a PDF, UTF-8 text or Markdown source")
    pages = [compact(page) for page in pages]
    if not any(pages) or sum(map(len, pages)) > 5_000_000:
        raise IntegrityError("The source needs a text layer of up to five million characters")
    return {"extractor": extractor, "pages": pages}


def document(ledger, index, protocol, event):
    target = index.get(event)
    if not _is_record(target, "evidence") or target["payload"].get("protocol") != protocol:
        raise IntegrityError("Use a full-text extract from the same protocol")
    artifacts = target["payload"]["artifacts"]
    record = ledger.json(artifacts["record"])
    if record.get("research_category") != EXTRACT or "attachment" not in artifacts:
        raise IntegrityError("Use a full-text extract event")
    return record, ledger.json(artifacts["attachment"])


def audit_extract(ledger, record, artifact, prior, *, verify_source=False):
    links = record.get("links", [])
    if len(links) != 1 or links[0].get("artifact") != "attachment" or "pointer" in links[0]:
        raise IntegrityError("A full-text extract must reference one original source")
    origin = prior.get(links[0]["event"])
    if not _is_record(origin, "evidence") or origin["payload"].get("protocol") != record["protocol"]:
        raise IntegrityError("Full text and original source must belong to the same protocol")
    original_artifacts = origin["payload"]["artifacts"]
    metadata = ledger.json(original_artifacts["record"])
    if (metadata.get("research_category") != ORIGINAL or "attachment" not in original_artifacts
            or not all(_text(metadata.get(key)) for key in ("origin", "version", "filename"))):
        raise IntegrityError("Full text requires a versioned original source attachment")
    extracted = ledger.json(artifact)
    if (not isinstance(extracted, dict) or extracted.keys() != {"extractor", "pages"}
            or not _text(extracted["extractor"]) or not isinstance(extracted["pages"], list)
            or not all(isinstance(page, str) and compact(page) == page for page in extracted["pages"])
            or not any(extracted["pages"])):
        raise IntegrityError("Invalid archived full-text pages")
    data = ledger.get(original_artifacts["attachment"])
    if extracted["extractor"] == "utf-8/form-feed":
        if encode(extracted) != encode(extract(data, ".txt")):
            raise IntegrityError("Archived full text differs from the UTF-8 original")
    elif not data.startswith(b"%PDF-") or not extracted["extractor"].startswith("pypdf "):
        raise IntegrityError("Full-text extractor does not match the original format")
    elif verify_source and encode(extracted) != encode(extract(data, ".pdf")):
        raise IntegrityError("Archived full text differs from the original PDF extraction")


def passage(ledger, index, protocol, citation):
    if not isinstance(citation, dict) or not _text(citation.get("event")) or type(citation.get("page")) is not int:
        raise IntegrityError("A citation requires a full-text event and one-based page")
    _, extracted = document(ledger, index, protocol, citation["event"])
    page = citation["page"]
    if not 1 <= page <= len(extracted["pages"]):
        raise IntegrityError("Citation page does not exist")
    quote = citation.get("quote")
    if not _text(quote) or len(quote) > 600:
        raise IntegrityError("A citation requires a bounded verbatim passage")
    quote = compact(quote)
    text = extracted["pages"][page - 1]
    start = text.find(quote)
    link = {"event": citation["event"], "artifact": "attachment", "locator": f"Page {page}",
            "pointer": f"/pages/{page - 1}"}
    if start < 0 or text.find(quote, start + 1) >= 0:
        return link, None
    return link, {"start": start, "end": start + len(quote), "quote": quote}
