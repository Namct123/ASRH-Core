"""Offline consistency checks for plan numerics and registered source facts."""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext
import re
import unicodedata

from .ledger import IntegrityError, encode
from .study import _is_record, _point


CATEGORY = "research-content-check"
FIELDS = ("paper_contribution", "baseline", "primary_metric", "decision_rule", "falsifier")
STATEMENT_FIELDS = (*FIELDS, "working_title", "data_and_split", "reproducibility", "limitations")
DECISION_FIELDS = {"decision_rule", "falsifier"}
NUMBER = re.compile(r"(?<![\w.])[-+]?(?:\d+(?:[.,]\d+)?|[.,]\d+)(?:[eE][-+]?\d+)?(?!\w|[.,]\d)")


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _fold(text):
    return unicodedata.normalize("NFKC", text).casefold()


def _variables(text, aliases):
    folded = _fold(text)
    return sorted(name for name, names in aliases.items()
                  if any(re.search(r"(?<!\w)" + re.escape(_fold(alias)) + r"(?!\w)", folded) for alias in names))


def _facts(ledger, protocol, index, entries, aliases):
    facts = {}
    for item in entries:
        if (not isinstance(item, dict) or not all(_text(item.get(key)) for key in
                                                   ("id", "event", "pointer", "quantity", "unit"))
            or item["id"] in facts or item.get("kind") not in ("observation", "threshold")):
            raise IntegrityError("Each source fact needs a unique ID, evidence event, pointer, quantity, unit and kind")
        variables = item.get("variables")
        if (not isinstance(variables, list) or not variables or not all(
            _text(name) and name in aliases for name in variables
        ) or len(variables) != len(set(variables))):
            raise IntegrityError("Source fact variables must use registered variable IDs")
        target = index.get(item["event"])
        if not _is_record(target, "evidence") or target["payload"].get("protocol") != protocol:
            raise IntegrityError("Source facts must link to evidence from this protocol")
        source_record = ledger.json(target["payload"]["artifacts"]["record"])
        artifact = target["payload"]["artifacts"].get("attachment")
        category = source_record.get("research_category", "")
        if artifact is None or (isinstance(category, str) and category.startswith("research-")):
            raise IntegrityError("Use an attached source artifact for facts, rather than another role response")
        number = _point(ledger, artifact, item["pointer"])
        if type(number) not in (int, float) or not Decimal(str(number)).is_finite():
            raise IntegrityError("A source fact pointer must resolve to a finite JSON number")
        facts[item["id"]] = {**item, "variables": sorted(variables), "value": number}
        if item["kind"] == "threshold":
            rationale = _point(ledger, artifact, item.get("rationale_pointer"))
            if not _text(rationale):
                raise IntegrityError("A source threshold requires a rationale in its archived source")
            facts[item["id"]]["rationale"] = rationale
    return facts


def _check_statements(ledger, protocol, index, plan, items, links, findings):
    from .fulltext import compact, passage

    if not isinstance(items, list) or len(items) > 150:
        raise IntegrityError("Supply a list of up to 150 source review statements")
    by_field = {field: [] for field in STATEMENT_FIELDS}
    reviewed = []
    for item in items:
        if not isinstance(item, dict) or not all(_text(item.get(key)) for key in ("field", "text", "verdict", "reason")):
            raise IntegrityError("Each statement needs a field, exact plan text, verdict and reason")
        field, verdict = item["field"], item["verdict"]
        citations = item.get("citations", [])
        if field not in by_field or verdict not in ("supported", "contradicted", "uncertain", "design"):
            raise IntegrityError("Unknown plan field or statement verdict")
        if not isinstance(citations, list) or len(citations) > 5 or (verdict == "design" and citations):
            raise IntegrityError("Use up to five passages for a source statement")
        if verdict in ("supported", "contradicted") and not citations:
            raise IntegrityError("A support or contradiction verdict requires at least one passage")
        text = compact(item["text"])
        by_field[field].append(text)
        finding = {"field": field, "statement": len(reviewed)}
        anchors = []
        for citation in citations:
            link, anchor = passage(ledger, index, protocol, citation)
            if link not in links:
                links.append(link)
            if anchor is None:
                findings.append({**finding, "code": "passage_missing_or_ambiguous", "source": link})
            anchors.append({**link, "span": anchor})
        if verdict in ("contradicted", "uncertain"):
            findings.append({**finding, "code": f"statement_{verdict}", "reason": item["reason"]})
        reviewed.append({"field": field, "text": text, "verdict": verdict, "reason": item["reason"], "passages": anchors})
    for field, statements in by_field.items():
        if " ".join(statements) != compact(plan[field]):
            findings.append({"field": field, "code": "statement_coverage_mismatch"})
    if not any(item["verdict"] == "supported" for item in reviewed):
        findings.append({"code": "no_source_supported_statement"})
    return reviewed


def evaluate(ledger, protocol, index, plan_key, manifest):
    target = index.get(plan_key)
    if not _is_record(target, "evidence") or target["payload"].get("protocol") != protocol:
        raise IntegrityError("Use a plan from this research protocol")
    artifacts = target["payload"]["artifacts"]
    doc = ledger.json(artifacts["record"])
    if doc.get("research_category") != "research-plan-response":
        raise IntegrityError("Content check requires a plan response")
    outcome = ledger.json(artifacts["attachment"])
    if outcome["status"] != "complete":
        raise IntegrityError("Content check requires a structurally validated plan")
    plan = outcome["response"]
    if not isinstance(manifest, dict) or manifest.keys() - {"statements"} != {"variables", "facts", "bindings"}:
        raise IntegrityError("Content check requires variable aliases, source facts and numeric bindings")
    aliases = manifest["variables"]
    if not isinstance(aliases, dict) or not all(
        _text(name) and isinstance(names, list) and names and all(map(_text, names))
        for name, names in aliases.items()
    ):
        raise IntegrityError("Variable aliases must map variable IDs to nonempty text lists")
    if not isinstance(manifest["facts"], list) or not isinstance(manifest["bindings"], list):
        raise IntegrityError("Source facts and bindings must be lists")
    facts = _facts(ledger, protocol, index, manifest["facts"], aliases)
    numerals = {field: set(NUMBER.findall(plan[field])) for field in FIELDS}
    bindings, findings, checks = {}, [], []
    used_facts = set()
    for item in manifest["bindings"]:
        if not isinstance(item, dict) or not all(_text(item.get(key)) for key in ("field", "literal", "use")):
            raise IntegrityError("A binding requires a field, literal and use")
        field, literal = item["field"], item["literal"]
        pair = (field, literal)
        if field not in numerals or literal not in numerals[field] or pair in bindings:
            raise IntegrityError("Bindings must identify a distinct numeric literal in a checked plan field")
        bindings[pair] = item
        finding = {"field": field, "literal": literal}
        if item["use"] == "design":
            if not _text(item.get("rationale")) or field in DECISION_FIELDS:
                findings.append({**finding, "code": "design_rationale_missing_or_threshold_unbound"})
            continue
        if item["use"] not in ("observation", "threshold") or not all(
            _text(item.get(key)) for key in ("fact", "quantity", "unit")
        ):
            raise IntegrityError("An observation or threshold binding requires a fact, quantity and unit")
        fact = facts.get(item["fact"])
        if fact is None:
            raise IntegrityError("A binding refers to an unknown source fact")
        used_facts.add(item["fact"])
        variables = _variables(plan[field], aliases) or _variables(plan["primary_metric"], aliases)
        if len(literal) > 64:
            findings.append({**finding, "code": "numeric_precision_out_of_range"})
            continue
        try:
            value = Decimal(literal.replace(",", "."))
        except InvalidOperation:
            findings.append({**finding, "code": "numeric_precision_out_of_range"})
            continue
        source_value = Decimal(str(fact["value"]))
        exponent = value.as_tuple().exponent
        if abs(exponent) > 200 or abs(source_value.adjusted()) > 200:
            findings.append({**finding, "code": "numeric_precision_out_of_range"})
            continue
        with localcontext() as context:
            context.prec = 420
            rounded = source_value.quantize(Decimal(1).scaleb(exponent), rounding=ROUND_HALF_UP)
        threshold = field in DECISION_FIELDS or item["use"] == "threshold"
        checks.append({**finding, "fact": item["fact"], "source_value": fact["value"],
                       "numeric_match": rounded == value, "variables": variables})
        for key, actual, expected in (("variables", variables, fact["variables"]),
                                      ("quantity", item["quantity"], fact["quantity"]),
                                      ("unit", item["unit"], fact["unit"])):
            if actual != expected:
                findings.append({**finding, "code": f"{key}_mismatch", "actual": actual, "expected": expected})
        if rounded != value:
            findings.append({**finding, "code": "numeric_mismatch", "source_value": fact["value"]})
        if threshold and fact["kind"] != "threshold":
            findings.append({**finding, "code": "observed_value_used_as_threshold", "fact": item["fact"]})
        elif not threshold and fact["kind"] != "observation":
            findings.append({**finding, "code": "threshold_used_as_observation", "fact": item["fact"]})
    for field, values in numerals.items():
        for literal in sorted(values):
            if (field, literal) not in bindings:
                findings.append({"field": field, "literal": literal, "code": "unbound_numeric_literal"})
    links = [{"event": plan_key, "artifact": "attachment", "locator": "Plan fields", "pointer": "/response"}]
    for key in sorted(used_facts):
        fact = facts[key]
        links.append({"event": fact["event"], "artifact": "attachment", "locator": key, "pointer": fact["pointer"]})
    result = {"status": "held" if findings else "pass", "plan": plan_key, "checked_fields": list(FIELDS),
              "checks": checks, "findings": findings, "source_facts": {key: facts[key] for key in sorted(used_facts)}}
    if "statements" in manifest:
        result["statements"] = _check_statements(ledger, protocol, index, plan, manifest["statements"], links, findings)
        result["status"] = "held" if findings else "pass"
    return result, links


def audit_receipt(ledger, document, artifact, prior):
    receipt = ledger.json(artifact)
    if not isinstance(receipt, dict) or receipt.keys() != {"manifest", "result"} or not isinstance(receipt["result"], dict):
        raise IntegrityError("Invalid content check receipt")
    key = receipt["result"].get("plan")
    if not _text(key):
        raise IntegrityError("Content check receipt is missing its plan")
    result, links = evaluate(ledger, document["protocol"], prior, key, receipt["manifest"])
    if encode(result) != encode(receipt["result"]) or links != document.get("links"):
        raise IntegrityError("Content check receipt does not match the archived plan and sources")
