"""Benchmark adapters for the unchanged claim and panel reviewers."""
from ..ledger import digest, encode
from ..planning.claims import audit_claims, index
from ..planning.nli import consensus, predict_all
from ..planning.panel import iterate
from ..v2.experiment import require


def review(packet, panel, models=(), recorded=None):
    docs = [dict(pages=[s], sha256=digest(s.encode())) for s in packet["documents"]]
    entries = index(docs)
    row, = audit_claims([dict(text=packet["claim"], refs=packet["refs"])], docs, entries)
    flagged = row["status"] in ("conflict", "wrong_source", "missing_citation")
    pairs = {}

    def vote(premise, claim):
        key = digest(encode([premise, claim]))
        if key not in pairs:
            votes = (predict_all(models, premise, claim) if recorded is None
                     else recorded[key]["votes"])
            pairs[key] = dict(premise=premise, claim=claim, votes=votes, verdict=consensus(panel, votes))
        return key, pairs[key]["verdict"]

    history, stop = [], None
    edited = row["action"] == "suggest"
    final = row["revision"] if edited else row
    accepted = final["status"] == "verbatim"
    if panel:
        history, stop = iterate({"claims": [row]}, entries, vote, 3, version=3)
        flagged |= history[0]["claims"][0]["status"] == "counterevidence"
        final = history[-1]["claims"][0]
        edited = final["edited"]
        accepted = stop == "stable" and final["status"] == "supported_signal"
    require(recorded is None or recorded == pairs, "Invalid vote archive")
    action = ("repair" if edited else "keep") if accepted else "hold"
    if stop == "model_failure":
        action = "failed"
    return dict(action=action, text=final["text"], refs=final["refs"], flagged=flagged,
                edited=edited, initial=row, history=history, stop=stop, pairs=pairs)
