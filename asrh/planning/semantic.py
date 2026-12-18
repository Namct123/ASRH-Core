"""Optional advisory reading of paraphrases. Never changes an evidence decision."""
from http.client import HTTPException

from ..v2.experiment import require
from ..workflows import ollama
from .claims import index, reference, words
from .deliberation import packet, validate


def contexts(row, entries):
    """Choose one high-overlap complete sentence per cited page or document."""
    hits = {}
    terms = words(row["text"])
    for ref in row["refs"][:4]:
        best = None
        for item, tokens, _ in entries:
            if ref not in (reference(item), f'D{item["doc"]}') or len(item["quote"]) > 700:
                continue
            shared = terms & tokens
            if not shared:
                continue
            score = len(shared) / len(tokens | terms)
            if not best or score > best[0]:
                best = (score, item)
        if best:
            item = best[1]
            hits[f'{reference(item)}@{item["start"]}'] = item
    return hits


def read_paraphrases(plan, docs, request, recorded=None):
    entries = index(docs)
    records, pin = [], {}
    rows = plan["citations"]["result"]["passages"]
    for row in rows:
        if row["status"] != "inconclusive":
            continue
        evidence = contexts(row, entries)
        if not evidence or len(row["text"]) > 800:
            row["advisory"] = dict(verdict="insufficient", reason="No bounded context")
            continue
        call = packet("reader", "Does the passage support ALL parts of the claim? Choose insufficient "
                      "if the claim is incomplete, speculative or only partly supported. "
                      "Return JSON with fields citation, reason (under 20 words) and verdict "
                      "(supports, contradicts or insufficient).",
                      dict(claim=row["text"], passages={k: v["quote"] for k, v in evidence.items()}),
                      "reason", citation=list(evidence), verdict=["insufficient", "contradicts", "supports"])
        call["unicode"] = True
        call["schema"]["properties"]["reason"].update(minLength=1, maxLength=180)
        if recorded is None:
            record = dict(input=call, receipt={})
            try:
                ollama.respond(call, request["model"], record["receipt"], schema=call["schema"],
                               options=request["options"].copy())
            except (OSError, HTTPException, ValueError, KeyError, TypeError) as error:
                record["error"] = type(error).__name__
        else:
            require(len(records) < len(recorded), "Missing semantic receipt")
            record = recorded[len(records)]
            require(record["input"] == call, "Semantic input changed")
        records.append(record)
        try:
            out = validate(call, record, request, pin)
            row["advisory"] = dict(**out, passage=evidence[out["citation"]])
        except (ValueError, KeyError, TypeError):
            row["advisory"] = dict(verdict="failed", reason="Invalid or incomplete local response")
    require(recorded is None or len(records) == len(recorded), "Extra semantic receipt")
    return records
