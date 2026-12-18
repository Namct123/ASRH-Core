"""Paired descriptive comparisons. No inference across correlated mutations."""
from ..planning.claims import reference
from ..v2.experiment import require


def backed(pred, gold):
    kind = gold["kind"]
    key = "elsewhere" if kind == "attribution" else kind
    passages = pred["initial"]["evidence"].get(key, [])
    if any(reference(p) in gold["refs"] and p["quote"] == gold["answer"] for p in passages):
        return True
    return bool(pred["history"]) and any(
        h["anchored"] and h["verdict"] == "contradiction" and reference(h["passage"]) in gold["refs"]
        for h in pred["history"][0]["claims"][0]["hits"])


def score(case, pred):
    gold, packet = case["gold"], case["packet"]
    want, got = gold["action"], pred["action"]
    correct = want == got
    if want == "repair":
        correct &= pred["edited"] and pred["text"] == gold["answer"] and pred["refs"] == gold["refs"]
    else:
        correct &= not pred["edited"] and pred["text"] == packet["claim"] and pred["refs"] == packet["refs"]
    flag = pred["flagged"] and got != "failed"
    return dict(id=case["id"], domain=case["domain"], group=case["group"], kind=gold["kind"],
                expected=want, actual=got, correct=correct, detected=flag and want == "repair",
                critique=flag and want == "repair" and backed(pred, gold),
                false_flag=flag and want == "keep", harmful_edit=want == "keep" and pred["edited"],
                unsafe=got in ("keep", "repair") and not correct)


def rate(rows, key):
    count = sum(r[key] for r in rows)
    return dict(count=count, total=len(rows), rate=count / len(rows) if rows else None)


def metrics(rows):
    valid, faults, holds = ([r for r in rows if r["expected"] == action]
                            for action in ("keep", "repair", "hold"))
    return dict(correct=rate(rows, "correct"), detection=rate(faults, "detected"),
                grounded_critique=rate(faults, "critique"), exact_repair=rate(faults, "correct"),
                repair_precision=rate([r for r in rows if r["actual"] == "repair"], "correct"),
                retained=rate(valid, "correct"), false_flags=rate(valid, "false_flag"),
                harmful_edits=rate(valid, "harmful_edit"), safe_hold=rate(holds, "correct"),
                unsafe=rate(rows, "unsafe"), failures=sum(r["actual"] == "failed" for r in rows))


def breakdown(rows, summarize):
    return {key: {v: summarize([r for r in rows if r[key] == v]) for v in sorted({r[key] for r in rows})}
            for key in ("domain", "kind", "group")}


def report(cases, predictions):
    rows = [score(c, predictions[c["id"]]) for c in cases]
    return dict(overall=metrics(rows), cases=rows, **breakdown(rows, metrics))


def compare(base, new):
    require(base["protocol"] == new["protocol"], "Different benchmark, split or scorer")
    old = {r["id"]: r for r in base["cases"]}
    rows = new["cases"]
    require(len(old) == len(rows) == len(base["cases"]) and set(old) == {r["id"] for r in rows},
            "Unpaired cases")

    def changes(subset):
        wins = [r["id"] for r in subset if r["correct"] and not old[r["id"]]["correct"]]
        losses = [r["id"] for r in subset if not r["correct"] and old[r["id"]]["correct"]]
        return dict(gains=wins, regressions=losses, unchanged=len(subset)-len(wins)-len(losses),
                    delta_correct=len(wins)-len(losses))

    return dict(protocol=new["protocol"], baseline=base["candidate"], candidate=new["candidate"],
                before=base["overall"], after=new["overall"], identical=base["receipts"] == new["receipts"],
                overall=changes(rows), **breakdown(rows, changes))
