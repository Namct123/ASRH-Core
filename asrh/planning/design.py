"""Deterministic proposal generation. Titles are retrieval data, never instructions."""
from collections import Counter
from pathlib import Path
import re
import unicodedata

from ..v2.experiment import strict_json
from ..v2.protocol import preflight

HERE = Path(__file__).parent


def normalize(text):
    text = unicodedata.normalize("NFKD", text.casefold().replace("đ", "d"))
    return " ".join(re.findall(r"[a-z0-9]+", text))


def contains(text, phrase):
    key = normalize(phrase)
    return bool(key) and f" {key} " in f" {normalize(text)} "


def choose(topic, custom=None):
    if custom is not None:
        return "custom", custom
    profiles = strict_json((HERE/"profiles.json").read_bytes())
    matches = [(k,p) for k,p in profiles.items() if any(contains(topic,x) for x in p["aliases"])]
    if len(matches) == 1:
        return matches[0]
    return ("ambiguous" if matches else "unknown"), None


def validate_profile(p):
    def strings(items):
        return isinstance(items,list) and bool(items) and all(isinstance(x,str) and normalize(x) for x in items)

    if not isinstance(p,dict) or not strings([p.get(k) for k in (
            "query","metric","unit","baseline","candidate","replication","control","confound")]):
        raise ValueError("Missing comparison, endpoint or controls")
    if (not isinstance(p.get("anchors"),list) or len(p["anchors"]) < 2
            or not all(strings(group) for group in p["anchors"])
            or p.get("alternative") not in ("less","greater","two-sided")
            or not isinstance(p.get("input"),dict) or not isinstance(p.get("options"),list)
            or not 2 <= len(p["options"]) <= 4):
        raise ValueError("Expected anchors and 2–4 paired comparison options")
    for option in p["options"]:
        if (not isinstance(option,dict) or not strings(option.get("terms"))
                or not strings([option.get(k) for k in ("condition","query","counterexample")])
                or not isinstance(option.get("parameters"),dict)
                or len(p["query"]+" "+option["query"]) > 500):
            raise ValueError("Invalid comparison option")
    if len({o["condition"] for o in p["options"]}) != len(p["options"]):
        raise ValueError("Duplicate comparison")


def screen(snapshots, profile):
    records = {}
    for i,snapshot in enumerate(snapshots):
        for j,row in enumerate(snapshot["records"]):
            title, doi = row.get("title"), row.get("doi")
            if not isinstance(title,str) or not isinstance(doi,str):
                continue
            doi = re.sub(r"^https?://(?:dx[.])?doi[.]org/","",doi.strip().lower())
            if (not re.fullmatch(r"10[.]\d{4,9}/[^\s]{1,220}",doi)
                    or re.match(r"^(table|figure|supplement)\b", title.strip(), re.I)):
                continue
            if not all(any(contains(title,x) for x in group) for group in profile["anchors"]):
                continue
            item = records.setdefault(doi, dict(title=title, doi=doi, level="METADATA_ONLY", locators=[]))
            item["locators"].append([i,j])
    return sorted(records.values(),key=lambda r:r["doi"])


def propose(topic, p, records):
    options = []
    direction = {"less":"thấp hơn","greater":"cao hơn","two-sided":"khác"}[p["alternative"]]
    for idx,o in enumerate(p["options"]):
        terms = o["terms"]+[o["query"],o["condition"]]
        hits = [r["doi"] for r in records if any(contains(r["title"],word) for word in terms)]
        focus = any(contains(topic,word) for word in terms)
        nearest = sorted(records,key=lambda r: (
            r["doi"] not in hits, -len(set(normalize(p["query"]+" "+o["query"]).split())
                                      & set(normalize(r["title"]).split())),r["doi"]))
        question = f'{topic} — Trong điều kiện {o["condition"]}, {p["candidate"]} so với {p["baseline"]} thay đổi {p["metric"]} thế nào?'
        hypothesis = (f'Khi có {o["condition"]}, {p["metric"]} trung bình của phương án '
                      f'{p["candidate"]} {direction} đối chứng {p["baseline"]}.')
        # Distinguish frequently recurring title terms from direct condition matches.
        excluded = set(normalize(p["query"]+" "+o["query"]).split())
        excluded.update("from with using data under based methods comparative study analysis".split())
        context = Counter(word for r in records for word in set(normalize(r["title"]).split())
                          if word not in excluded and len(word)>3 and not word.isdigit())
        recurring = sorted((w for w,n in context.items() if n>=2), key=lambda w:(-context[w],w))[:3]
        comparison = [dict(doi=r["doi"],matched=[w for w in terms if contains(r["title"],w)],
                           check=f'Đối chiếu {o["condition"]} và cách tính {p["metric"]}.')
                      for r in nearest[:3]]
        prior_check = ("Có tiêu đề nhắc tới điều kiện này. Ưu tiên kiểm tra trùng lặp tại " + hits[0]
                       if hits else "Kiểm tra toàn văn gần nhất tại "+nearest[0]["doi"])
        options.append(dict(id=idx+1,condition=o["condition"],question=question,hypothesis=hypothesis,
                            topic_focus=focus,comparisons=comparison,recurring=recurring,nearby=[r["doi"] for r in nearest[:3]],overlap=hits,
                            novelty="UNVERIFIED",intent="replication" if hits else "candidate_gap",
                            critique=dict(counterexample=o["counterexample"], confound=p["confound"],
                                          control=p["control"],prior_check=prior_check+". So đối chứng và đơn vị lặp trước khi kết luận.",
                                          rejection="Chỉ ghi nhận hỗ trợ khi p ≤ 0,05 theo kiểm định đã chọn. p cao hơn chưa đủ để kết luận. Không đổi hướng kiểm định sau khi xem kết quả.")))
    return sorted(options,key=lambda x:(not x["topic_focus"],bool(x["overlap"]),x["id"]))


def design(request,snapshots):
    p = request["profile"]
    if not p:
        return dict(status="HOLD", reason="Chủ đề chưa rõ hoặc ngoài các mẫu. Cung cấp --profile.",records=[],options=[])
    records = screen(snapshots,p)
    if len({normalize(r["title"]) for r in records}) < 2:
        return dict(status="HOLD",reason="Cần ít nhất hai tiêu đề khác nhau có DOI phù hợp.",records=records,options=[])
    options = propose(request["topic"],p,records)
    selected = options[0]
    option = p["options"][selected["id"]-1]
    params = {**p["input"],**option["parameters"]}
    protocol = dict(schema=2,synthetic=True,stage="development",worker="python",
                    question=selected["question"],hypothesis=selected["hypothesis"],
                    baseline=p["baseline"],candidate=p["candidate"],metrics={p["metric"]:p["unit"]},
                    criterion="permutation",analysis=dict(design="paired",replication=p["replication"],
                    alternative=p["alternative"],alpha=0.05,confidence=0.95,bootstrap=4000,
                    seed=4131,missing="reject",permutations="exact"),
                    timeout=5,retries=1,budget=dict(cpu=request["cpu"],tokens=0),
                    cases=[dict(id=f"pair-{i+1}",seed=4100+i,input=dict(params,condition=selected["condition"],control=p["control"])) for i in range(8)])
    checks = preflight(protocol)
    valid = checks["preflight_report.json"]["status"] == "PASS"
    return dict(status="PENDING_HUMAN_REVIEW" if valid else "HOLD",records=records,options=options,
                selected=selected["id"],protocol=protocol,preflight=checks,
                reason="Chờ người nghiên cứu duyệt." if valid else "Giao thức chưa qua preflight.",
                sample_rationale="8 cặp cho 256 phép đổi dấu. Chỉ thử luồng, chưa có tính công suất thống kê.",
                ranking="Ưu tiên điều kiện nêu trong chủ đề, sau đó hướng ít dấu hiệu trùng trên tiêu đề, rồi thứ tự mẫu.",
                limitations="Chỉ sàng lọc tiêu đề. Chưa kiểm chứng tính mới, tính độc lập hay khả năng hoán đổi trong cặp.")
