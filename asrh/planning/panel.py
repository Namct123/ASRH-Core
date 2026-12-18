"""Bounded counterevidence search and evidence-preserving revision."""
from collections import Counter
from itertools import combinations
import re

from ..ledger import digest, encode
from ..v2.experiment import require
from .claims import NEGATIVE, NUMBER, index, reference, skeleton, words
from .nli import consensus

SIGNALS = re.compile(r"\b(?:however|except|unlike|cannot|not|fails?|worse|limited|never|lower|higher)\b", re.I)


def retrieve(state, entries):
    """Search all supplied texts, reserving space outside the cited location."""
    text, refs = state["text"], state["refs"]
    query = words(text)
    base = skeleton(text)
    ranked = []
    for item, terms, pattern in entries:
        quote = item["quote"]
        common = query & terms
        if not common or len(quote) > 900:
            continue
        cited = reference(item) in refs or f'D{item["doc"]}' in refs
        overlap = len(common) / len(query | terms)
        exact = quote == text
        mismatch = pattern == base and not exact and (
            NUMBER.findall(quote) != NUMBER.findall(text) or
            bool(NEGATIVE.search(quote)) != bool(NEGATIVE.search(text)))
        ranked.append(dict(passage=item, cited=cited, exact=exact, mismatch=mismatch,
                           relevance=round(overlap, 6), cue=bool(SIGNALS.search(quote))))
    if not ranked:
        return []
    best = sorted(ranked, key=lambda h: (h["exact"], h["relevance"]), reverse=True)
    counter = sorted(ranked, key=lambda h: (h["mismatch"], h["relevance"] + .12*h["cue"]), reverse=True)
    chosen = []
    for group in ([h for h in best if h["cited"]], [h for h in counter if not h["cited"]],
                  [h for h in counter if h["cue"] or h["mismatch"]], counter):
        for hit in group:
            if hit not in chosen:
                chosen.append(hit)
                break
    return chosen


def anchored(text, passage):
    # Mere agreement on a shared topic is weak evidence of contradiction.
    ignore = {"can", "cannot", "not", "never", "are", "does", "did", "was", "the"}
    terms = words(text) - ignore
    common = terms & words(passage)
    return len(common) >= 2 and len(common) >= .6 * len(terms)


def inspect_claim(state, entries, vote, version):
    hits = retrieve(state, entries)
    for h in hits:
        h["pair"], h["verdict"] = vote(h["passage"]["quote"], state["text"])
        if version >= 2:
            h["anchored"] = h["exact"] or h["mismatch"] or anchored(state["text"], h["passage"]["quote"])
    active = [h for h in hits if h.get("anchored", True)]
    flags = {h["verdict"] for h in active}
    if any(h["verdict"] == "failed" for h in hits):
        flags.add("failed")
    supported = any(h["cited"] and h["verdict"] == "entailment" for h in active)
    counter = any(h["mismatch"] or h["verdict"] == "contradiction" for h in active)
    if "failed" in flags:
        status = "failed"
    elif counter:
        status = "counterevidence"
    elif "disagree" in flags:
        status = "disputed"
    elif supported and state["text"].endswith((".", "!", "?")):
        status = "supported_signal"
    else:
        status = "unresolved"
    return dict(**state, status=status, hits=hits)


def repair(row, original, version):
    if row["status"] in ("failed", "disputed") or row["edited"]:
        return None
    if version >= 2 and original["action"] == "withdraw" and row["status"] == "counterevidence":
        # Replace only by a single complete counterquote, never invent a paraphrase.
        active = [h for h in row["hits"] if h["anchored"]]
        contradictions = [h["passage"] for h in active if h["verdict"] == "contradiction"]
        if (len(contradictions) == 1 and row["refs"] and not original["invalid"]
                and not any(h["verdict"] == "entailment" for h in active)):
            target = contradictions[0]
            if target["quote"] != row["text"] and target["quote"].endswith("."):
                return dict(id=row["id"], text=target["quote"], refs=[reference(target)], edited=True)
        return None
    proposed = original.get("revision", {})
    if original["action"] != "suggest" or proposed.get("status") != "verbatim":
        return None
    # Never rewrite a free paraphrase to satisfy a vote. Require an attested correction.
    matches = [h for h in row["hits"] if h["passage"]["quote"] == proposed["text"]
               and reference(h["passage"]) in proposed["refs"]]
    if not matches or any((h["mismatch"] or h["verdict"] == "contradiction")
                          and h.get("anchored", True) and h not in matches for h in row["hits"]):
        return None
    return dict(id=row["id"], text=proposed["text"], refs=proposed["refs"], edited=True)


def iterate(source, entries, vote, limit, version):
    originals = source["claims"]
    state = [dict(id=i, text=r["text"], refs=r["refs"], edited=False)
             for i, r in enumerate(originals, 1)]
    history = []
    seen = set()
    for step in range(limit+1):
        key = digest(encode([(s["text"], s["refs"]) for s in state]))
        if key in seen:
            return history, "cycle"
        seen.add(key)
        rows = [inspect_claim(s, entries, vote, version) for s in state]
        history.append(dict(version=step, state=key, claims=rows))
        if any(r["status"] == "failed" for r in rows):
            return history, "model_failure"
        if version >= 2 and step:
            last = history[-2]["edit"]
            if rows[last["id"]-1]["status"] != "supported_signal":
                return history, "revision_not_supported"
        # One change per round so regression is attributable to a single edit.
        for i, row in enumerate(rows):
            new = repair(row, originals[i], version)
            if new:
                if step == limit:
                    return history, "round_limit"
                history[-1]["edit"] = dict(id=new["id"], reason=("counterquote" if originals[i]["action"] == "withdraw" else originals[i]["status"]), after=new)
                state[i] = new
                break
        else:
            return history, "stable"
    raise AssertionError("unreachable")


def evaluate(source, docs, panel, limit, infer, recorded=None, version=2):
    entries = index(docs)
    pairs = {}

    def vote(premise, claim):
        key = digest(encode([premise, claim]))
        if key not in pairs:
            if recorded is None:
                votes = infer(premise, claim)
            else:
                require(key in recorded and recorded[key]["premise"] == premise and
                        recorded[key]["claim"] == claim, "Pair replay mismatch")
                votes = recorded[key]["votes"]
            pairs[key] = dict(premise=premise, claim=claim, votes=votes,
                              verdict=consensus(panel, votes))
        return key, pairs[key]["verdict"]

    history, stop = iterate(source, entries, vote, limit, version)
    hypothesis = inspect_claim(dict(text=source["hypothesis"], refs=[]), entries, vote, version)
    require(recorded is None or encode(recorded) == encode(pairs), "Vote replay mismatch")
    final = history[-1]["claims"]
    counts = dict(Counter(r["status"] for r in final))
    risks = []
    if source["status"] != "PENDING_HUMAN_REVIEW" or source["decision"]:
        risks.append("parent_not_pending")
    if version >= 2 and any(step.get("edit", {}).get("reason") == "counterquote" for step in history):
        risks.append("counterquote_requires_review")
    if stop != "stable":
        risks.append(stop)
    if counts.get("supported_signal", 0) != len(final):
        risks.append("check_claims")
    if hypothesis["status"] in ("counterevidence", "disputed", "failed"):
        risks.append("challenge_hypothesis")
    if source["risk"] == "flagged":
        risks.append("prior_overlap")
    if any(v["verdict"] == "failed" for v in pairs.values()):
        risks.append("incomplete_panel")
    return dict(history=history, stop=stop, hypothesis=hypothesis, risks=risks,
                counts=counts, pairs=pairs)


def rank(sources, results, priorities, version=3):
    """Lexicographic review priority, with explicit pairwise reasons and preserved ties."""
    keys = {}
    for name, source in sources.items():
        result = results[name]
        counts = result["counts"]
        pref = priorities.get(name, {})
        keys[name] = dict(clear_for_review=int(not result["risks"]),
                          panel_complete=int("incomplete_panel" not in result["risks"]),
                          no_counter=int(not counts.get("counterevidence") and
                                         result["hypothesis"]["status"] != "counterevidence"),
                          no_flagged_overlap=int(source["risk"] != "flagged"),
                          supported_fraction=round(counts.get("supported_signal", 0) / len(source["claims"]), 6))
        if version >= 3:
            # Exact duplicate claims cannot supply multiple independent signals.
            unique = {}
            for row in result["history"][-1]["claims"]:
                text = row["text"].casefold()
                unique[text] = unique.get(text, True) and row["status"] == "supported_signal"
            keys[name]["supported_fraction"] = round(sum(unique.values()) / len(unique), 6)
            keys[name]["distinct_supported"] = sum(unique.values())
        if pref:
            keys[name].update(value=pref["value"], feasibility=pref["feasibility"],
                              affordability=6-pref["cost"])
    names = sorted(keys)
    ordered = sorted(names, key=lambda n: tuple(keys[n].values()), reverse=True)
    groups = []
    for name in ordered:
        if not groups or keys[groups[-1][0]] != keys[name]:
            groups.append([])
        groups[-1].append(name)
    comparisons = []
    for a, b in combinations(ordered, 2):
        reason = next((k for k in keys[a] if keys[a][k] != keys[b][k]), "tie")
        comparisons.append(dict(left=a, right=b, winner=None if reason == "tie" else a, reason=reason))
    return dict(status="inconclusive", input_refs=[sources[n]["review_hash"] for n in names],
                limitations=["Review priority only. No scientific novelty verified.",
                             "Correlated training data and retrieval errors remain possible."],
                result=dict(ranking=groups, criteria=keys, comparisons=comparisons))
