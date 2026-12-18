"""Independent local NLI review across P4.3 journals. No approval or execution."""
from contextlib import closing
from functools import partial

from ..ledger import Ledger, encode
from ..v2.experiment import require, strict_json
from .deliberation import finish, read_document
from .nli import Classifier, predict_all, validate_panel
from .panel import evaluate, rank
from .review import audited, directory, save


def load_candidate(workspace, name):
    with closing(Ledger(directory(workspace, name))) as old, old.writer():
        request, _, plan, key, decision, _ = audited(old, name)
        require(request["engine"] == "revision-v1", "Challenge requires P4.3 revisions")
        documents = [old.json(e["payload"]["artifacts"]["data"]) for e in old.events("document")]
        require(all(d["pages"] and d["sha256"] for d in documents), "Missing source text")
        originals = {d["sha256"]: old.get(d["sha256"]) for d in documents}
        source = dict(project=name, topic=request["topic"], review_hash=key, status=plan["status"],
                      decision=decision["action"] if decision else None,
                      claims=plan["citations"]["result"]["passages"],
                      hypothesis=plan["protocol"]["hypothesis"], count=len(documents),
                      risk=plan["gap"]["result"].get("overlap_risk", "unknown"))
        return source, documents, originals


def summarize(request, sources, results):
    ranking = rank(sources, results, request["priorities"], request.get("revision", 1))
    return dict(status="ADVISORY_ONLY", reason="Chỉ xếp thứ tự xem xét. Không cấp quyền chạy.",
                records=list(sources.values()), options=ranking["result"]["ranking"],
                ranking=ranking, analyses=results)


def validate_request(request):
    names = request["candidates"]
    require(1 <= len(names) <= 12 and len(names) == len(set(names)), "Use 1–12 distinct plans")
    require(1 <= request["rounds"] <= 5, "Use 1–5 revision rounds")
    validate_panel(request["panel"])
    prefs = request["priorities"]
    require(isinstance(prefs, dict) and (not prefs or set(prefs) == set(names)), "Rate every plan or none")
    for rating in prefs.values():
        require(isinstance(rating, dict) and set(rating) == {"value", "cost", "feasibility"}
                and all(type(v) is int and 1 <= v <= 5 for v in rating.values()), "Use integer ratings 1–5")


def replay_challenge(request, events, data):
    validate_request(request)
    stream = iter(zip(events, data))

    def take(kind, name):
        event, value = next(stream, (None, None))
        require(event and event["kind"] == kind and event["name"] == name, "Invalid panel sequence")
        if kind == "document":
            require(event["payload"]["artifacts"]["original"] == value["sha256"], "Document mismatch")
        return value

    extra = [take("document", f"extra-{i}") for i in range(request["extra"])]
    sources, results = {}, {}
    for name in request["candidates"]:
        source = sources[name] = take("candidate", name)
        require(source["project"] == name, "Candidate mismatch")
        docs = [take("document", f"{name}-D{i+1}") for i in range(source["count"])]
        pairs = take("panel", name)
        results[name] = evaluate(source, docs + extra, request["panel"], request["rounds"], None, pairs,
                                 version=request.get("revision", 1))
        require(encode(results[name]["history"]) == encode(take("rounds", name)), "History mismatch")
    plan = summarize(request, sources, results)
    require(encode(take("ranking", "ranking.json")) == encode(plan["ranking"]) and
            next(stream, None) is None, "Ranking mismatch")
    return plan


def challenge(workspace, project, candidates, folders, rounds=3, priorities=None, paths=None):
    require(folders and 2 <= len(folders) <= 4 and candidates, "Supply --candidate and two or more --nli")
    require(len(paths or []) <= 4 and project not in candidates, "Invalid extra sources or project")
    models = [Classifier(folder) for folder in folders]
    request = dict(engine="challenge-v1", schema=1, revision=3, project=project, candidates=candidates,
                   panel=[m.info for m in models], rounds=rounds, extra=len(paths or []),
                   priorities=strict_json(priorities.read_bytes()) if priorities else {})
    validate_request(request)
    root = directory(workspace, project)
    root.mkdir(parents=True, exist_ok=False)
    sources, results = {}, {}
    with closing(Ledger(root, create=True)) as ledger:
        parent = save(ledger, "topic", project, request, None)

        def archive(name, doc):
            nonlocal parent
            artifacts = dict(data=ledger.object(doc), original=doc["sha256"])
            parent = ledger.append("document", name, dict(schema=1, parent=parent, artifacts=artifacts))

        extra = []
        for i, path in enumerate(paths or []):
            doc = read_document(path, ledger)
            require(doc["pages"], "Could not read supplementary full text")
            archive(f"extra-{i}", doc)
            extra.append(doc)
        for name in candidates:
            source, docs, originals = load_candidate(workspace, name)
            sources[name] = source
            parent = save(ledger, "candidate", name, source, parent)
            for i, doc in enumerate(docs, 1):
                ledger.put(originals[doc["sha256"]])
                archive(f"{name}-D{i}", doc)
            result = results[name] = evaluate(source, docs + extra, request["panel"], rounds,
                                               partial(predict_all, models))
            parent = save(ledger, "panel", name, result["pairs"], parent)
            parent = save(ledger, "rounds", name, result["history"], parent)
        plan = summarize(request, sources, results)
        parent = save(ledger, "ranking", "ranking.json", plan["ranking"], parent)
        (root/"ranking.json").write_bytes(encode(plan["ranking"]))
        return finish(root, ledger, request, plan, parent)


def render_challenge(request, plan, key, safe):
    lines = ["# Phản biện và xếp hạng ngách", key, plan["reason"],
             "Mô hình · " + ", ".join(safe(m["family"]) for m in request["panel"]),
             "Mức đồng thuận yêu cầu từng mô hình đạt 0,80. Cần kiểm tra lại cả ngữ cảnh và ý nghĩa.",
             "## Ưu tiên xem xét"]
    for i, group in enumerate(plan["options"], 1):
        lines.append(f'{i}. ' + safe(", ".join(group)))
    if request.get("revision", 1) >= 2:
        lines.append("Tín hiệu ngoài phạm vi từ khóa vẫn được lưu. Câu thay bằng nguyên văn phản chứng "
                     "cần người nghiên cứu xem lại. Thứ hạng không xác nhận tính mới.")
    for source in plan["records"]:
        result = plan["analyses"][source["project"]]
        lines += ["## " + safe(source["project"]), safe(source["topic"]), source["review_hash"],
                  "Cảnh báo · " + safe(", ".join(result["risks"]) or "Chưa có cờ tự động"),
                  "Điểm dừng · " + safe(result["stop"])]
        if request.get("revision", 1) >= 3:
            criteria = plan["ranking"]["result"]["criteria"][source["project"]]
            lines.append(f'Số câu riêng biệt có tín hiệu hỗ trợ · {criteria["distinct_supported"]}. '
                         f'Tỷ lệ sau khử trùng lặp · {criteria["supported_fraction"]:.1%}.')
        for step in result["history"]:
            if "edit" in step:
                edit = step["edit"]
                lines.append(f'Vòng {step["version"]+1} · câu {edit["id"]} · ' +
                             safe(edit["reason"]) + " → " + safe(edit["after"]["text"]))
        for row in result["history"][-1]["claims"] + [result["hypothesis"]]:
            lines.append("### " + str(row.get("id", "Giả thuyết")) + " · " + safe(row["status"]))
            lines.append(safe(row["text"]))
            for h in row["hits"]:
                p = h["passage"]
                label = "" if h.get("anchored", True) else " (ít từ khóa chung)"
                lines.append(f'- D{p["doc"]}P{p["page"]} [{p["start"]}, {p["end"]}) · ' +
                             safe(h["verdict"]) + label + " · " + safe(p["quote"]))
    return "\n\n".join(lines)+"\n"
