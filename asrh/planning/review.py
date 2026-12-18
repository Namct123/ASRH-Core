"""Append-only planning history. No experiment imports or job creation."""
from contextlib import closing
import json
import time

from ..ledger import Ledger, encode, digest
from ..v2.experiment import strict_json
from ..v2.store import location
from ..workflows.literature import search_snapshot
from .design import HERE, choose, validate_profile, design


def directory(workspace, project):
    root = location(workspace,project).parent.parent / "plans-v1" / project
    if root.resolve() != root:
        raise ValueError("Linked plan directory")
    return root


def discover(request,catalog):
    profile = request["profile"]
    if not profile:
        return []
    query = profile["query"]
    if catalog is not None:
        records = strict_json(catalog.read_bytes())
        if not isinstance(records,list) or not all(isinstance(r,dict) for r in records):
            raise ValueError("Expected local metadata list")
        return [dict(query=query,search_provider="local",records=records)]
    queries = [query]+[query+" "+o["query"] for o in profile["options"]]
    snapshots = []
    for text in queries:
        snapshot = search_snapshot(text,request["limit"],request["provider"])
        snapshots.append(snapshot)
        for response in snapshot["providers"]:
            if response.get("http_status") in (429,502,503,504):
                time.sleep(5)
                retry = search_snapshot(text,request["limit"],response["provider"])
                retry["retry_of"] = snapshots.index(snapshot)
                snapshots.append(retry)
    return snapshots


def save(ledger,kind,name,data,parent):
    return ledger.append(kind,name,dict(schema=1,parent=parent,artifacts={"data":ledger.object(data)}))


def compact(plan):
    return dict(status=plan["status"],reason=plan["reason"],records=len(plan["records"]),
                options=len(plan["options"]),selected=plan.get("selected"))


def create(workspace, project, topic, provider="local", limit=7, catalog=None, profile=None, cpu=80):
    if not topic or not topic.strip() or len(topic)>500 or not 1 <= limit <= 20:
        raise ValueError("Topic of 1–500 characters and limit of 1–20 required")
    if catalog and provider != "local":
        raise ValueError("Use a local catalog or an explicit provider")
    name,p = choose(topic,strict_json(profile.read_bytes()) if profile else None)
    if p is not None:
        validate_profile(p)
    request = dict(schema=1,project=project,topic=topic,profile_name=name,profile=p,
                   provider=provider,limit=limit,cpu=cpu,engine="deterministic-v1")
    root = directory(workspace,project)
    if root.exists():
        raise ValueError("Plan exists. Use a new ID for revisions")
    if provider == "local" and catalog is None:
        catalog = HERE/"catalog.json"
    snapshots = discover(request,catalog)
    plan = design(request,snapshots)
    root.mkdir(parents=True,exist_ok=False)
    with closing(Ledger(root,create=True)) as ledger:
        parent = save(ledger,"topic",project,request,None)
        for snapshot in snapshots:
            parent = save(ledger,"search",provider,snapshot,parent)
        key = save(ledger,"review",plan["status"],plan,parent)
        ledger.audit()
        review = dict(review_hash=key,**plan)
        (root/"review.json").write_text(json.dumps(review,ensure_ascii=False,indent=2),encoding="utf8")
        (root/"review.md").write_text(render(request,plan,key,snapshots),encoding="utf8")
        return dict(**compact(plan),review_hash=key,path=str(root/"review.md"),
                    providers=coverage(snapshots))


def coverage(snapshots):
    return [dict(query=s["query"],records=len(s["records"]),
                 providers={p["provider"]:p["status"] for p in s.get("providers",[])})
            for s in snapshots]


def audited(ledger,project):
    receipt = ledger.audit()
    events = ledger.events()
    data = []
    previous = None
    for event in events:
        if event["payload"]["parent"] != previous:
            raise ValueError("Broken plan provenance")
        previous = event["digest"]
        data.append(ledger.json(event["payload"]["artifacts"]["data"]))
    if not events or data[0]["project"] != project:
        raise ValueError("Project mismatch")
    decision = None
    if events[-1]["kind"] == "human_review":
        decision = data.pop()
        events.pop()
    full = data[0].get("engine") in ("fulltext-v1", "revision-v1", "challenge-v1")
    if (len(events)<2 or events[0]["kind"]!="topic" or events[-1]["kind"]!="review"
            or not full and any(e["kind"]!="search" for e in events[1:-1])):
        raise ValueError("Incomplete history")
    request, snapshots, plan = data[0],data[1:-1],data[-1]
    if request["engine"] == "challenge-v1":
        from .challenge import replay_challenge
        if decision is not None:
            raise ValueError("Advisory ranking cannot carry a decision")
        expected = replay_challenge(request, events[1:-1], snapshots)
        snapshots = []
    elif request["engine"] == "revision-v1":
        from .revision import replay_revision
        expected = replay_revision(request, events[1:-1], snapshots)
        snapshots = []
    elif full:
        from .deliberation import replay
        expected = replay(request, events[1:-1], snapshots)
        snapshots = []
    else:
        expected = design(request, snapshots)
    if encode(expected) != encode(plan):
        raise ValueError("Proposal replay mismatch")
    key = events[-1]["digest"]
    if decision and (decision["review_hash"] != key or decision["protocol_hash"] != digest(encode(plan["protocol"]))):
        raise ValueError("Decision binding mismatch")
    return request,snapshots,plan,key,decision,receipt


def inspect_plan(workspace,project,action,review_hash=None,reviewer=None,reason=None):
    root = directory(workspace,project)
    with closing(Ledger(root)) as ledger, ledger.writer():
        request,snapshots,plan,key,decision,receipt = audited(ledger,project)
        if action in ("approve","reject","export","verify"):
            if request["engine"] == "challenge-v1":
                if (root/"ranking.json").read_bytes() != encode(plan["ranking"]):
                    raise ValueError("Ranking copy differs from the ledger")
            if request["engine"] == "revision-v1":
                from .revision import ARTIFACTS
                for name, field in ARTIFACTS.items():
                    if (root/name).read_bytes() != encode(plan[field]):
                        raise ValueError("Analysis copy differs from the ledger")
            review = strict_json((root/"review.json").read_bytes())
            if (encode(review) != encode(dict(review_hash=key,**plan))
                    or (root/"review.md").read_text(encoding="utf8") != render(request,plan,key,snapshots)):
                raise ValueError("Review copy differs from the ledger")
        if action in ("approve","reject"):
            if (decision or key != review_hash or plan["status"] != "PENDING_HUMAN_REVIEW"
                    or not (reviewer or "").strip() or not (reason or "").strip()):
                raise ValueError("Review needs pending plan, exact hash, human reviewer and reason")
            decision = dict(action=action,reviewer=reviewer,reason=reason,review_hash=key,
                            protocol_hash=digest(encode(plan["protocol"])))
            save(ledger,"human_review",action,decision,key)
            receipt = ledger.audit()
        if action == "export":
            if not decision or decision["action"]!="approve":
                raise ValueError("Human approval required")
            path = root/"protocol.json"
            with path.open("xb") as file:
                file.write(encode(plan["protocol"]))
            return dict(path=str(path),protocol_hash=decision["protocol_hash"])
        result = dict(**compact(plan),review_hash=key,decision=decision,integrity=receipt,
                      providers=coverage(snapshots))
        if decision:
            result.update(status={"approve":"APPROVED","reject":"REJECTED"}[decision["action"]],
                          reason=decision["reason"])
        if action == "show":
            result.update(request=request,review=plan)
        if action == "trace":
            result["events"]=ledger.events()
        return result


def render(request,plan,key,snapshots):
    def safe(value):
        return "".join(("\\"+c if c in "\\`*_{}[]()<>#!|" else c)
                       for c in " ".join(value.split()))

    if request["engine"] == "challenge-v1":
        from .challenge import render_challenge
        return render_challenge(request, plan, key, safe)
    if request["engine"] == "revision-v1":
        from .revision import render_revision
        return render_revision(request, plan, key, safe)
    if request["engine"] == "fulltext-v1":
        from .deliberation import render_review
        return render_review(request, plan, key, safe)

    lines = ["# Phiếu duyệt đề xuất nghiên cứu",safe(request["topic"]),plan["reason"],
             "Mã bản dự thảo",key,"## Phạm vi tìm kiếm"]
    for s in coverage(snapshots):
        lines.append(f'- {safe(s["query"])} · {s["records"]} bản ghi · {dict(sorted(s["providers"].items())) or "local"}')
    lines += ["## Tài liệu cần đối chiếu toàn văn"]
    for r in plan["records"]:
        lines.append(f'- {safe(r["title"])} · DOI {safe(r["doi"])}')
    if plan["options"]:
        lines += ["## Xếp hạng hướng nghiên cứu",plan["ranking"],plan["limitations"]]
        for o in plan["options"]:
            lines += [f'### Hướng {o["id"]} · {safe(o["condition"])}',safe(o["question"]),
                      safe(o["hypothesis"]), "Bài gần theo tiêu đề · "+safe(", ".join(o["nearby"])),
                      "Dấu hiệu trùng · "+safe(", ".join(o["overlap"]) or "Chưa thấy trong tiêu đề")]
            if o["recurring"]:
                lines.append("Từ khóa lặp lại trong tiêu đề để tìm tiếp · "+safe(", ".join(o["recurring"])))
            if o["overlap"]:
                lines.append("Tạm coi là hướng tái lập cho đến khi kiểm tra toàn văn.")
            lines += ["- "+safe(text) for text in (o["critique"][k] for k in ("counterexample","confound","control","prior_check","rejection"))]
        p = plan["protocol"]
        lines += [f'## Giao thức dự thảo cho hướng {plan["selected"]}',plan["sample_rationale"],
                  "Đơn vị lặp · "+safe(p["analysis"]["replication"]),
                  "Thông số mỗi cặp · "+safe(json.dumps(p["cases"][0]["input"],ensure_ascii=False,sort_keys=True)),
                  "Hướng kiểm định · "+p["analysis"]["alternative"],
                  f'Ngân sách {p["budget"]["cpu"]} giây CPU đặt trước, tối đa 5 giây mỗi lượt.',
                  "Kiểm hoán vị ghép cặp, mức 0,05. Khoảng bootstrap 95% từ 4.000 lần lấy mẫu.",
                  "Kiểm tra phạm vi, toàn văn, đối chứng, tham số, tiêu chí và ngân sách trong review.json trước khi duyệt. Chưa chạy thực nghiệm."]
    return "\n\n".join(lines)+"\n"
