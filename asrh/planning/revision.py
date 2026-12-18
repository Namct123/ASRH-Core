"""One bounded, offline critique and revision before any human decision."""
from contextlib import closing
import json
import re

from ..ledger import Ledger, digest, encode
from ..v2.experiment import require, strict_json
from ..v2.protocol import preflight
from .claims import audit_claims, index, reference, words
from .deliberation import draft, finish, read_document
from .review import audited, directory, save

ARTIFACTS = {"citation-audit.json": "citations", "evolution.json": "evolution", "gap.json": "gap"}


def from_plan(request, plan):
    roles = plan.get("roles", {})
    require(all(role in roles for role in ("synthesist", "proposer", "skeptic", "methodologist")),
            "Requires a completed full-text role sequence")
    synthesis, skeptic = roles["synthesist"], roles["skeptic"]
    refs = [v for k, v in synthesis.items() if k.startswith("source_")]
    claims = []
    for key in ("comparison", "gap"):
        if key == "comparison" or not synthesis[key].strip().endswith("?"):
            claims.append(dict(origin=key, text=synthesis[key], refs=refs))
    for key in ("challenge", "counterexample"):
        if not skeptic[key].strip().endswith("?"):
            claims.append(dict(origin=key, text=skeptic[key], refs=[skeptic["citation"]]))
    return dict(topic=request["topic"], claims=claims, proposal=roles["proposer"],
                control=roles["methodologist"]["control"], overlap=skeptic["verdict"],
                parent_status=plan["status"], gap=synthesis["gap"])


def field(obj, name):
    value = obj.get(name)
    require(isinstance(value, str) and value.strip() and len(value) <= 1000, "Missing or invalid " + name)
    return " ".join(value.split())


def assess_gap(brief, p, rows, entries, docs, issues):
    arms = [words(p[k]) for k in ("candidate", "baseline")]
    condition = words(p["condition"])
    nearby = []
    for item, tokens, _ in entries:
        if all(arm and arm <= tokens for arm in arms):
            nearby.append(dict(ref=reference(item), passage=item,
                               condition_match=bool(condition and condition <= tokens)))
    nearby.sort(key=lambda x: not x["condition_match"])
    overlap = brief.get("overlap", "uncertain")
    if overlap != "uncertain" or any(x["condition_match"] for x in nearby):
        issues.append("prior_overlap_or_relevance")
    supported = {item["doc"] for row in rows if row["action"] == "retain"
                 for item in row["evidence"]["exact"]}
    if len(supported) < 2:
        issues.append("insufficient_source_coverage")
    if len({digest(encode(d["pages"])) for d in docs}) != len(docs):
        issues.append("duplicate_text")
    return dict(comparison=brief.get("gap", brief["topic"]), novelty="UNVERIFIED",
                prior_signal=overlap, nearest=nearby[:5], matching_sentences=len(nearby),
                source_coverage=[len(supported), len(docs)],
                verified_sentences=sum(r["action"] == "retain" for r in rows),
                total_sentences=len(rows), confidence="inconclusive",
                next_search=" ".join(p[k] for k in ("baseline", "candidate", "condition", "metric")),
                cost="8 pairs, 80 CPU seconds proposed, not measured",
                value="requires domain review")


def revise(brief, request, issues):
    old = brief["proposal"]
    require(isinstance(old, dict), "Expected proposal")
    p = {k: field(old, k) for k in ("baseline", "candidate", "condition", "metric", "unit",
                                    "hypothesis", "falsifier", "replication")}
    if p["baseline"].casefold() == p["candidate"].casefold():
        issues.append("identical_arms")
    if any(k not in p["hypothesis"].casefold() for k in
           (p["baseline"].casefold(), p["candidate"].casefold())):
        issues.append("check_original_arms")
    if request.get("revision", 1) >= 3 and request["objective"]:
        opposite = ("increase|higher|greater|increases" if request["objective"] == "lower"
                    else "decrease|lower|less|reduces")
        if re.search(r"\b(" + opposite + r")\b", p["hypothesis"], re.I):
            issues.append("check_effect_direction")
    if not request["replication"]:
        issues.append("confirm_independent_unit")
    else:
        p["replication"] = request["replication"]
    p["metric"] = re.sub(r"\s+", "_", p["metric"])
    direction = request["objective"]
    if not direction:
        issues.append("specify_direction")
    else:
        low = direction == "lower"
        sign, opposite = ("<", ">=") if low else (">", "<=")
        delta = f'Mean paired {p["metric"]} difference ({p["unit"]}), {p["candidate"]} minus {p["baseline"]}'
        p.update(hypothesis=f'{delta} {sign} 0 under {p["condition"]}.',
                 rival=f'{delta} {opposite} 0 under {p["condition"]}.',
                 falsifier="Evidence against the predicted direction requires the entire 95% interval "
                           + ("above" if low else "below") + " zero. An interval crossing or touching zero "
                           "is inconclusive. Check independence and interval validity before interpretation.")
    return p


def second_pass(rows, docs, entries, p, brief, gap, issues, version):
    """Recheck a new claim set. Never drop an unresolved claim to improve coverage."""
    candidates = []
    for row in rows:
        chosen = row["revision"] if row["action"] == "suggest" else row
        candidates.append(dict(text=chosen["text"], refs=chosen["refs"], origin=row["origin"]))
    revised = audit_claims(candidates, docs, entries)
    require(len(revised) == len(rows), "Revision lost claims")
    corrected = [r["id"] for r, new in zip(rows, revised)
                 if r["action"] == "suggest" and new["action"] == "retain"]
    remaining = [r["id"] for r in revised if r["action"] != "retain"]
    # Keep the first-pass flags visible even when all proposed corrections check out.
    if all(r["action"] == "retain" for r in revised) and corrected:
        issues[:] = [x for x in issues if x not in ("conflict", "wrong_source")]
    gap["rechecked_sentences"] = len(rows) - len(remaining)
    gap["source_comparison"] = []
    for n in range(1, len(docs)+1):
        targets = {k: words(p[k]) for k in ("baseline", "candidate", "condition", "metric")}
        terms = set.union(*targets.values())
        best = None
        for item, tokens, _ in entries:
            if item["doc"] != n or not tokens & terms:
                continue
            score = len(tokens & terms)
            if not best or score > best["matched_terms"]:
                best = dict(ref=reference(item), passage=item, matched_terms=score,
                            query_terms=len(terms), absent=sorted(terms - tokens),
                            fields=[k for k, v in targets.items() if v and v <= tokens])
        gap["source_comparison"].append(dict(doc=n, closest=best))
    gap["feasibility"] = "review_controls" if any(x in issues for x in (
        "confirm_independent_unit", "identical_arms", "preflight", "check_original_arms",
        "specify_direction")) else "structural_only"
    gap["overlap_risk"] = ("flagged" if "prior_overlap_or_relevance" in issues else
                           "both_arms_mentioned" if gap["matching_sentences"] else "unknown")
    gap["recommendation"] = "revise" if issues else "human_review"
    old = brief["proposal"]["falsifier"].casefold()
    critique = []
    if re.search(r"no significant|not significant|p\s*>|không có ý nghĩa", old):
        critique.append("non_significance_is_not_falsification")
    metric = p["metric"].replace("_", " ") if version >= 3 else p["metric"]
    if not words(metric) & words(old):
        critique.append("original_falsifier_missing_metric")
    if not any(x in old for x in ("interval", "threshold", "ngưỡng", "khoảng")):
        critique.append("original_falsifier_missing_decision_boundary")
    return dict(claims=candidates, corrected=corrected, unresolved=remaining,
                original_critique=critique, checks=[r["status"] for r in revised])


def evaluate(request, brief, docs):
    require(isinstance(brief, dict) and isinstance(brief.get("claims"), list), "Expected claims")
    topic, control = field(brief, "topic"), field(brief, "control")
    entries = index(docs)
    rows = audit_claims(brief["claims"], docs, entries)
    issues = sorted({r["status"] for r in rows if r["action"] != "retain"})
    if brief.get("parent_status") == "HOLD":
        issues.append("resolve_parent_hold")
    p = revise(brief, request, issues)
    gap = assess_gap(brief, p, rows, entries, docs, issues)
    protocol = draft(request, dict(question=topic), p, dict(control=control))
    checks = preflight(protocol)
    if checks["preflight_report.json"]["status"] != "PASS":
        issues.append("preflight")
    if any(not d["pages"] for d in docs):
        issues.append("unreadable_source")
    gap["recommendation"] = "revise" if issues else "human_review"
    review = {}
    if request.get("revision", 1) >= 2:
        review["second_pass"] = second_pass(rows, docs, entries, p, brief, gap, issues, request["revision"])
    refs = [request["input_hash"]] + [d["sha256"] for d in docs if d["sha256"]]
    limitations = ["Text matches only. DOI, interpretation, generality and novelty require review."]

    def artifact(status, result):
        return dict(status=status, input_refs=refs, limitations=limitations, result=result)

    original = brief["proposal"]
    changes = {k: dict(before=original.get(k), after=v) for k, v in p.items() if original.get(k) != v}
    citations = artifact("pass" if all(r["action"] == "retain" for r in rows) else "inconclusive",
                         dict(verified=gap["verified_sentences"], passages=rows))
    evolution = artifact("blocked" if issues else "pass",
                         dict(parent_ids=[request.get("prior_review", request["input_hash"])],
                              changes=changes, issues=issues, revision=p,
                              original_falsifier_retired=bool(request["objective"]),
                              review_required=True, **review))
    return dict(status="HOLD" if issues else "PENDING_HUMAN_REVIEW",
                reason="Cần xử lý các điểm còn mở." if issues else "Chờ người nghiên cứu duyệt.",
                records=[dict(name=d["name"], sha256=d["sha256"], pages=len(d["pages"])) for d in docs],
                options=[p], selected=None if issues else 1, protocol=protocol, preflight=checks,
                citations=citations, gap=artifact("inconclusive", gap), evolution=evolution)


def replay_revision(request, events, data):
    n = request["count"]
    offset = n+1+int("model" in request)
    require(len(events) == offset+len(ARTIFACTS) and events[0]["kind"] == "input"
            and digest(encode(data[0])) == request["input_hash"], "Revision input mismatch")
    for i, event in enumerate(events[1:n+1], 1):
        require(event["kind"] == "document" and event["name"] == f"D{i}"
                and event["payload"]["artifacts"].get("original") == data[i]["sha256"], "Source mismatch")
    plan = evaluate(request, data[0], data[1:n+1])
    if "model" in request:
        from .semantic import read_paraphrases
        require(events[n+1]["kind"] == "reader", "Expected reader event")
        read_paraphrases(plan, data[1:n+1], request, data[n+1])
    for i, (name, key) in enumerate(ARTIFACTS.items(), offset):
        require(events[i]["kind"] == "analysis" and events[i]["name"] == name
                and encode(data[i]) == encode(plan[key]), "Analysis mismatch")
    return plan


def refine(workspace, project, source=None, brief_path=None, paths=None, objective=None, replication=None, model=None):
    require(objective in (None, "lower", "higher"), "Invalid direction")
    require(replication is None or (replication.strip() and len(replication) <= 300), "Invalid replication")
    root = directory(workspace, project)
    request = dict(engine="revision-v1", schema=1, project=project, cpu=80, revision=3,
                   objective=objective, replication=replication)
    if model:
        from ..workflows.ollama import _canonical
        request.update(model=_canonical(model),
                       options=dict(num_ctx=4096, num_predict=300, temperature=0, seed=21, num_batch=32))
    originals = {}
    if source:
        require(not paths and not brief_path, "Use one input mode")
        with closing(Ledger(directory(workspace, source))) as old, old.writer():
            prior, _, plan, key, _, _ = audited(old, source)
            require(prior["engine"] == "fulltext-v1", "Expected P4.2 plan")
            brief = from_plan(prior, plan)
            request.update(prior_project=source, prior_review=key)
            docs = [old.json(e["payload"]["artifacts"]["data"]) for e in old.events("document")]
            for doc in docs:
                if doc["sha256"]:
                    originals[doc["sha256"]] = old.get(doc["sha256"])
    else:
        require(brief_path and paths and 2 <= len(paths) <= 4, "Supply a brief and 2–4 local texts")
        brief = strict_json(brief_path.read_bytes())
        require(isinstance(brief, dict), "Expected a JSON object")
    request.update(topic=field(brief, "topic"), input_hash=digest(encode(brief)),
                   count=len(docs) if source else len(paths))
    root.mkdir(parents=True, exist_ok=False)
    with closing(Ledger(root, create=True)) as ledger:
        parent = save(ledger, "topic", project, request, None)
        parent = save(ledger, "input", "brief", brief, parent)
        if not source:
            docs = [read_document(path, ledger) for path in paths]
        for raw in originals.values():
            ledger.put(raw)
        for i, doc in enumerate(docs, 1):
            artifacts = dict(data=ledger.object(doc))
            if doc["sha256"]:
                artifacts["original"] = doc["sha256"]
            parent = ledger.append("document", f"D{i}", dict(schema=1, parent=parent, artifacts=artifacts))
        plan = evaluate(request, brief, docs)
        if model:
            from .semantic import read_paraphrases
            receipts = read_paraphrases(plan, docs, request)
            parent = save(ledger, "reader", "advisory", receipts, parent)
        for name, key in ARTIFACTS.items():
            parent = save(ledger, "analysis", name, plan[key], parent)
            (root/name).write_bytes(encode(plan[key]))
        return finish(root, ledger, request, plan, parent)


def render_revision(request, plan, key, safe):
    lines = ["# Phản biện và sửa dự thảo", safe(request["topic"]), key, plan["status"], plan["reason"],
             "Khớp câu chữ chỉ xác nhận vị trí. Chưa xác nhận tính mới hay diễn giải khoa học."]
    if "prior_review" in request:
        lines.append("Phiếu gốc · " + request["prior_review"])
    for i, d in enumerate(plan["records"], 1):
        lines.append(f'D{i} · {safe(d["name"])} · {d["sha256"]}')
    lines.append("## Đối chiếu từng câu")
    for r in plan["citations"]["result"]["passages"]:
        lines.append(f'### {r["id"]} · {r["status"]} · {r["action"]}')
        lines.append(safe(r["text"]) + " · " + safe(", ".join(r["refs"])))
        for kind, items in sorted(r["evidence"].items()):
            for item in items:
                lines.append(f'- {kind} · {reference(item)} [{item["start"]}, {item["end"]}) · ' + safe(item["quote"]))
        if "advisory" in r:
            a = r["advisory"]
            lines.append("Nhận xét mô hình, chưa xác minh · " + safe(a["verdict"]) + " · " + safe(a["reason"]))
            if "passage" in a:
                lines.append(safe(a["citation"]) + " · " + safe(a["passage"]["quote"]))
        if "revision" in r:
            edit = r["revision"]
            lines.append("Đề nghị sửa · " + safe(edit["text"]) + " · " + safe(", ".join(edit["refs"])))
    gap = plan["gap"]["result"]
    evo = plan["evolution"]["result"]
    lines += ["## Đánh giá ngách", safe(gap["comparison"]),
              f'Câu khớp {gap["verified_sentences"]}/{gap["total_sentences"]}. '
              f'Nguồn có câu khớp {gap["source_coverage"][0]}/{gap["source_coverage"][1]}. '
              f'Số câu nhắc cả hai phương án theo từ khóa · {gap["matching_sentences"]}.',
              "Tìm tiếp · " + safe(gap["next_search"]), "## Dự thảo sửa và kiểm tra lại"]
    if request.get("revision", 1) >= 3:
        lines.append("Quy ước · retain giữ câu gốc, suggest đề xuất sửa, withdraw rút câu chưa đủ căn cứ. "
                     "Các đoạn gần theo từ khóa chỉ dùng để tra cứu.")
    if "second_pass" in evo:
        check = evo["second_pass"]
        lines.append(f'Sau sửa · {gap["rechecked_sentences"]}/{gap["total_sentences"]} câu khớp. '
                     f'Nguy cơ trùng · {safe(gap["overlap_risk"])}.')
        for doc in gap["source_comparison"]:
            best = doc["closest"]
            if best:
                lines.append("Đoạn gần theo từ khóa · " + best["ref"] + " · " + safe(best["passage"]["quote"]))
        lines.append("Phản biện tiêu chí cũ · " + safe(", ".join(check["original_critique"]) or "Cần xem xét"))
    for name, edit in sorted(evo["changes"].items()):
        lines.append("- " + safe(name) + " · " + safe(str(edit["before"])) + " → " + safe(edit["after"]))
    lines += ["Kiểm tra lại · " + safe(", ".join(evo["issues"]) or "Chờ duyệt"),
              "Dự thảo tổng hợp P2.1 với 8 cặp. Cần thẩm định chiều hiệu ứng, công suất, đơn vị lặp, "
              "ngưỡng có ý nghĩa thực tiễn và đối chứng trước khi duyệt. Chưa chạy thực nghiệm."]
    return "\n\n".join(lines)+"\n"
