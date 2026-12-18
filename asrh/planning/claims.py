"""Conservative textual checks. A matching sentence is not semantic entailment."""
from collections import defaultdict
import re

from ..v2.experiment import require

REF = re.compile(r"\bD([1-9]\d{0,4})(?:P([1-9]\d{0,4}))?\b")
NUMBER = re.compile(r"(?<!\w)[+-]?\d+(?:[.,]\d+)?%?")
NEGATIVE = re.compile(r"\b(?:not|never|no|không|chưa)\b", re.I)


def sentences(text):
    for match in re.finditer(r".+?(?:[.!?]+(?=\s|$)|$)", text):
        quote = match.group().strip()
        if quote:
            yield match.start() + len(match.group()) - len(match.group().lstrip()), quote


def words(text):
    return set(re.findall(r"\w{3,}", text.casefold())) - set(
        "the and for this that with from are was have has will into khi của một các".split())


def skeleton(text):
    return " ".join(NEGATIVE.sub(" ", NUMBER.sub("#", text)).split())


def reference(item):
    return f'D{item["doc"]}P{item["page"]}'


def index(docs):
    entries = []
    for i, doc in enumerate(docs, 1):
        for page, text in enumerate(doc["pages"], 1):
            for start, quote in sentences(text):
                if len(quote) > 2000:
                    continue
                item = dict(doc=i, page=page, start=start, end=start+len(quote),
                            quote=quote, sha256=doc["sha256"])
                entries.append((item, words(quote), skeleton(quote)))
    return entries


def check(text, refs, entries, docs):
    """Compare complete sentences and scan all supplied sources for competing versions."""
    evidence = defaultdict(list)
    invalid = []
    for ref in refs:
        match = REF.fullmatch(ref)
        if not match or int(match[1]) > len(docs) or (
                match[2] and int(match[2]) > len(docs[int(match[1])-1]["pages"])):
            invalid.append(ref)
    tokens, base = words(text), skeleton(text)
    nearest = (0, None)
    for item, other, pattern in entries:
        cited = reference(item) in refs or f'D{item["doc"]}' in refs
        quote = item["quote"]
        if text == quote:
            evidence["exact" if cited else "elsewhere"].append(item)
        elif pattern == base and tokens:
            kind = "quantity" if NUMBER.findall(text) != NUMBER.findall(quote) else "negation"
            evidence[kind].append(item)
        elif tokens and cited:
            similarity = len(tokens & other) / len(tokens | other)
            if similarity > nearest[0]:
                nearest = similarity, item
    if nearest[0] >= 0.18:
        evidence["related"].append(nearest[1])
    if not refs or invalid:
        status = "missing_citation"
    elif evidence.get("quantity") or evidence.get("negation"):
        status = "conflict"
    elif evidence.get("exact"):
        status = "verbatim"
    elif evidence.get("elsewhere"):
        status = "wrong_source"
    else:
        status = "inconclusive"
    return dict(text=text, refs=refs, invalid=invalid, status=status,
                evidence={k: v[:3] for k, v in evidence.items()})


def audit_claims(claims, docs, entries):
    rows = []
    for claim in claims:
        require(isinstance(claim, dict) and isinstance(claim.get("text"), str)
                and claim["text"].strip() and len(claim["text"]) <= 3000, "Expected claim text")
        refs = claim.get("refs", [])
        require(isinstance(refs, list) and all(isinstance(x, str) for x in refs), "Expected citation list")
        for _, text in sentences(" ".join(claim["text"].split())):
            require(len(rows) < 100, "At most 100 sentences")
            inline = [m[0] for m in REF.finditer(text)]
            row = check(text, inline or refs, entries, docs)
            row.update(origin=claim.get("origin", "brief"), id=len(rows)+1)
            evidence = row["evidence"]
            # Only move an attribution when the sentence exists in one identifiable source.
            targets = evidence.get("elsewhere", [])
            if row["status"] == "wrong_source" and len(targets) == 1:
                row["revision"] = check(text, [reference(targets[0])], entries, docs)
            elif row["status"] == "conflict" and not (targets or evidence.get("exact")):
                alternatives = evidence.get("quantity", []) + evidence.get("negation", [])
                if len(alternatives) == 1:
                    other = alternatives[0]
                    if reference(other) in row["refs"] or f'D{other["doc"]}' in row["refs"]:
                        row["revision"] = check(other["quote"], [reference(other)], entries, docs)
            row["action"] = ("retain" if row["status"] == "verbatim" else
                             "suggest" if row.get("revision", {}).get("status") == "verbatim" else "withdraw")
            rows.append(row)
    require(rows, "No claims to review")
    return rows
