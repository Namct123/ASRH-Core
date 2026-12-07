"""Serial research workflow with immutable checkpoints and bounded attempts."""

import json
from pathlib import Path
import secrets
import tomllib

from .agents import AgentInput, OfflineProvider, tournament, verify_sources
from .lab import (TOOLS, BudgetExhausted, LabFailed, execute,
                  recover_interrupted_jobs)
from .ledger import IntegrityError, digest
from .science import analyze, claim_for, disjoint, trajectory_metrics, validate_claim
from .publication import assess, render_tex, render_figure

STAGES = """
INITIALIZED LITERATURE_DISCOVERY RESEARCH_GAP_VALIDATION HYPOTHESIS_GENERATION
HYPOTHESIS_TOURNAMENT FEASIBILITY_TEST PROTOCOL_DESIGN PROTOCOL_FROZEN
DEVELOPMENT_EXPERIMENTS FALSIFICATION DEVELOPMENT_VALIDATION CANDIDATE_FROZEN
SEALED_EVALUATION INDEPENDENT_REPRODUCTION EVIDENCE_VERIFICATION
MANUSCRIPT_GENERATION INDEPENDENT_PEER_REVIEW REVISION HUMAN_APPROVAL COMPLETE
""".split()
TERMINAL = {"COMPLETE", "FAILED", "INCONCLUSIVE", "NEGATIVE_RESULT",
            "BUDGET_EXHAUSTED", "BLOCKED", "TERMINATED"}
GATES = ("PASS", "FAIL", "INCONCLUSIVE", "NOT_APPLICABLE")
REQUIRED = (
    ("config", "source"), ("literature",), ("gap",), ("hypotheses",),
    ("tournament",), ("checks",), ("protocol_draft",), ("protocol",),
    ("training",), ("sensitivity",), ("validation",), ("candidate",),
    ("final", "sealed_request"), ("reproduction",), ("analysis", "claim"),
    ("latex", "figure"), ("reviews",), ("response", "latex"), (), ("approval",),
)


def load_config(path):
    path = Path(path)
    raw = path.read_text(encoding="utf-8")
    config = json.loads(raw) if path.suffix in {".json", ".yaml", ".yml"} else tomllib.loads(raw)
    return validate_config(config)


def validate_config(config):
    expected = {
        "project": {"name", "domain"},
        "execution": {"provider", "simulator", "sandbox_required"},
        "budget": {"max_jobs", "max_lab_seconds", "job_timeout_seconds", "max_revision_rounds"},
        "study": {"development_seed", "train_count", "validation_count", "final_count",
                  "minimum_improvement_m"},
        "publication": {"auto_submit", "human_approval_required", "minimum_internal_score"},
    }
    if (not isinstance(config, dict) or config.keys() != expected.keys()
            or any(not isinstance(config[k], dict) or config[k].keys() != keys for k, keys in expected.items())):
        raise ValueError("Unknown or missing configuration fields")
    if (not isinstance(config["project"]["name"], str) or not config["project"]["name"].strip()
        or len(config["project"]["name"]) > 100 or config["project"]["domain"] != "robotics"):
        raise ValueError("Invalid campaign name or domain")
    execution = config["execution"]
    if (execution["provider"] != "offline" or not isinstance(execution["simulator"], str)
            or execution["simulator"] not in TOOLS):
        raise ValueError("Only registered offline providers and simulators can execute")
    if type(execution["sandbox_required"]) is not bool:
        raise ValueError("sandbox_required must be a Boolean")
    budget = config["budget"]
    if any(type(budget[k]) is not int or budget[k] < 1 for k in budget):
        raise ValueError("Budget ceilings must be positive integers")
    study = config["study"]
    if type(study["development_seed"]) is not int or not 0 <= study["development_seed"] < 2**62:
        raise ValueError("Invalid development seed")
    for key, low in (("train_count", 8), ("validation_count", 10), ("final_count", 8)):
        if type(study[key]) is not int or not low <= study[key] <= 256 or study[key] % 2:
            raise ValueError(f"Invalid even scenario count: {key}")
    effect = study["minimum_improvement_m"]
    if type(effect) not in (int, float) or not 0 < effect <= 1:
        raise ValueError("minimum_improvement_m must be in (0, 1]")
    publication = config["publication"]
    if (publication["auto_submit"] is not False or publication["human_approval_required"] is not True
        or type(publication["minimum_internal_score"]) is not int
        or not 1 <= publication["minimum_internal_score"] <= 100):
        raise ValueError("Publication policy requires human approval and disables auto-submission")
    return config


def protocol_for(study):
    return {
        "version": 1,
        "question": "Does hybrid residual learning improve open-loop position forecasts versus identified physics?",
        "hypothesis": "Mean paired improvement exceeds the frozen practical threshold.",
        "independent_variables": ["predictor", "scenario stratum", "training sample size"],
        "dependent_variables": ["trajectory position RMSE", "wrapped heading RMSE",
                                "forward velocity RMSE", "endpoint position error"],
        "assumptions": ["planar reduced-order dynamics", "known zero initial state",
                        "command-only rollout", "independent draws within case strata"],
        "baselines": {"nominal": "fixed a priori ideal contact model",
                      "identified": "ridge fit with physically structured features",
                      "neural": "fixed-feature tanh network without an explicit nominal prediction"},
        "fairness": "Same training and evaluation trajectories. Fixed ridge penalty with zero tuning trials.",
        "split": {k: study[k] for k in ("train_count", "validation_count", "final_count")},
        "dataset": "Independent RNG streams, train nominal only, validation/final equally stratified.",
        "sample_size": "Small fixed pilot. Precision and power are limited.",
        "primary_metric": "mean trajectory position RMSE of identified minus hybrid, metres",
        "secondary": ["heading RMS", "forward velocity RMS", "endpoint RMS by trajectory",
                      "shifted position RMS", "split residual coverage", "low-data ablation"],
        "statistics": "Paired percentile bootstrap, 2000 replicates, resampling within stratum.",
        "bootstrap_seed": 1649,
        "minimum_improvement_m": study["minimum_improvement_m"],
        "decision": "Supported if interval lower bound exceeds threshold. Negative if upper bound "
                    "is at or below threshold. Otherwise inconclusive.",
        "ablation": "Compare with the same hidden features without a nominal residual term. "
                    "Report models retrained on first quarter of trajectories.",
        "robustness": "Report shifted performance and maximum endpoint change for 8 vs 16 substeps.",
        "calibration": "Use validation 90% rank quantile of hybrid trajectory RMSE. "
                       "Report final coverage separately in each stratum.",
        "max_sensitivity_m": .05,
        "reproduction_tolerance": 0,
        "threats": ["one simulator family", "synthetic noise and contact", "brief trajectories",
                    "coupled parameter shift", "small calibration and evaluation samples"],
    }


class Campaign:
    def __init__(self, ledger):
        self.ledger = ledger
        self.provider = OfflineProvider()

    def event(self, stage):
        result = self.ledger.latest("stage", stage)
        if result is None:
            raise IntegrityError(f"Required stage missing: {stage}")
        return result

    def ref(self, stage, name):
        return self.event(stage)["artifacts"][name]

    def value(self, stage, name):
        return self.ledger.json(self.ref(stage, name))

    @property
    def config(self):
        return self.value("INITIALIZED", "config")

    def gate(self, gate):
        for event in reversed(self.ledger.events("stage")):
            status = event["payload"].get("gates", {}).get(gate)
            if status is not None:
                return status
        return "INCONCLUSIVE"

    def commit(self, stage, artifacts, *, gates=None, metadata=None):
        current = self.ledger.state()
        expected = STAGES[0] if current is None else (
            STAGES[STAGES.index(current) + 1] if current in STAGES[:-1] else None)
        if stage != expected:
            raise IntegrityError(f"Transition from {current} to {stage} is forbidden")
        if set(artifacts) != set(REQUIRED[STAGES.index(stage)]):
            raise IntegrityError(f"Wrong artifacts for {stage}")
        if any(k not in {f"G{i}" for i in range(9)} or v not in GATES
               for k, v in (gates or {}).items()):
            raise IntegrityError("Invalid gate result")
        for key in artifacts.values():
            self.ledger.get(key)
        if stage == "COMPLETE":
            decision = self.ledger.json(artifacts["approval"])
            if (any(self.gate(f"G{i}") != "PASS" for i in range(8))
                or not decision.get("signed_by", "").strip() or decision.get("attested") is not True
                or (gates or {}).get("G8") != "PASS"):
                raise IntegrityError("Approval requires eight passing gates and human attestation")
            reviews = self.value("INDEPENDENT_PEER_REVIEW", "reviews")
            if reviews["total"] < self.config["publication"]["minimum_internal_score"]:
                raise IntegrityError("Review score below approval threshold")
        self.ledger.append("stage", stage, {"artifacts": artifacts, "gates": gates or {},
                                            "metadata": metadata or {}})

    def initialize(self, config, *, expected_source_sha256=None):
        if self.ledger.state():
            if self.config != config:
                raise IntegrityError("Campaign config is frozen")
            return
        laboratory = TOOLS[config["execution"]["simulator"]]
        laboratory.environment()
        source = laboratory.source_bytes()
        if expected_source_sha256 is not None and digest(source) != expected_source_sha256:
            raise IntegrityError("Simulation worker no longer matches preflight")
        self.commit("INITIALIZED", {"config": self.ledger.object(config),
                                    "source": self.ledger.put(source)})

    def termination(self, state, reason):
        if state not in TERMINAL - {"COMPLETE"} or self.ledger.state() in TERMINAL:
            raise ValueError("Invalid termination")
        self.ledger.append("stage", state, {"artifacts": {}, "gates": {}, "metadata": {"reason": reason}})

    def invoke(self, role, stage):
        return self.provider.respond(AgentInput(role, stage, {}))

    def job(self, name, request, evaluator=False):
        prior = [e for e in self.ledger.events("job_end") if e["payload"]["purpose"] == name]
        for event in prior:
            if event["payload"]["status"] == "success":
                start = next(row["payload"] for row in self.ledger.events("job_start")
                             if row["name"] == event["name"])
                if self.ledger.json(start["artifacts"]["input"]) != request:
                    raise IntegrityError("Attempt input differs from frozen job request")
                return event["payload"]["artifacts"]["result"]
        if len(prior) >= 2:
            raise LabFailed(f"Retry limit reached for {name}")
        return execute(self.ledger, name, request, self.ref("INITIALIZED", "source"),
                       self.config["budget"], evaluator=evaluator,
                       laboratory=TOOLS[self.config["execution"]["simulator"]])

    def reproduce(self, name="reproduction"):
        request = self.value("SEALED_EVALUATION", "sealed_request")
        key = self.job(name, request, evaluator=True)
        return self.ledger.object({
            "matched": key == self.ref("SEALED_EVALUATION", "final"),
            "comparison": "canonical raw result SHA-256 equality",
            "result": key, "fresh_process": True, "same_implementation": True,
        })

    def advance(self, stage):
        put = self.ledger.object
        study = self.config["study"]
        seed = study["development_seed"]
        if stage == "LITERATURE_DISCOVERY":
            sources = self.invoke("literature", stage)
            verify_sources(sources["sources"])
            self.commit(stage, {"literature": put(sources)})
        elif stage == "RESEARCH_GAP_VALIDATION":
            gap = self.invoke("gap", stage)
            self.commit(stage, {"gap": put(gap)}, gates={"G0": gap["novelty"]})
        elif stage == "HYPOTHESIS_GENERATION":
            self.commit(stage, {"hypotheses": put(self.invoke("generation", stage))})
        elif stage == "HYPOTHESIS_TOURNAMENT":
            ranked = tournament(self.value("HYPOTHESIS_GENERATION", "hypotheses")["candidates"])
            self.commit(stage, {"tournament": put(ranked)})
        elif stage == "FEASIBILITY_TEST":
            key = self.job("checks", {"job": "checks"})
            self.commit(stage, {"checks": key})
            if not all(self.ledger.json(key).values()):
                self.termination("FAILED", "Feasibility checks failed")
        elif stage == "PROTOCOL_DESIGN":
            protocol = protocol_for(study)
            if self.config["execution"]["simulator"] == "mujoco":
                protocol["plant"] = "MuJoCo 3.4.0 rigid-body contacts with bounded motor-speed control"
                protocol["robustness"] = "Report shifted performance and endpoint change at 64 vs 128 MuJoCo substeps."
            protocol["budget"] = self.config["budget"]
            protocol["selected_hypothesis"] = self.value("HYPOTHESIS_TOURNAMENT", "tournament")["selected"]
            self.commit(stage, {"protocol_draft": put(protocol)})
        elif stage == "PROTOCOL_FROZEN":
            self.commit(stage, {"protocol": self.ref("PROTOCOL_DESIGN", "protocol_draft")})
        elif stage == "DEVELOPMENT_EXPERIMENTS":
            key = self.job("train", {"job": "train", "seed": seed, "count": study["train_count"]})
            self.commit(stage, {"training": key})
        elif stage == "FALSIFICATION":
            key = self.job("sensitivity", {"job": "sensitivity", "seed": seed + 1, "count": 8})
            boundary = self.value("PROTOCOL_FROZEN", "protocol")["max_sensitivity_m"]
            passed = self.ledger.json(key)["endpoint_delta_m"] <= boundary
            self.commit(stage, {"sensitivity": key}, gates={"G1": "PASS" if passed else "FAIL"})
            if not passed:
                self.termination("FAILED", "Integration sensitivity exceeded tolerance")
        elif stage == "DEVELOPMENT_VALIDATION":
            candidate = self.parameters()
            key = self.job("validation", {"job": "validation", "seed": seed + 2,
                                          "count": study["validation_count"], **candidate})
            dataset = self.ledger.json(key)
            trajectory_metrics(dataset)
            disjoint(self.value("DEVELOPMENT_EXPERIMENTS", "training")["data"], dataset["data"])
            self.commit(stage, {"validation": key})
        elif stage == "CANDIDATE_FROZEN":
            self.commit(stage, {"candidate": put(self.parameters())})
        elif stage == "SEALED_EVALUATION":
            issued = self.ledger.latest("sealed", "request")
            if issued is None:
                request = {"job": "final", "seed": (2**62) | secrets.randbits(62),
                           "count": study["final_count"],
                           **self.value("CANDIDATE_FROZEN", "candidate")}
                issued = {"artifacts": {"sealed_request": put(request)}}
                self.ledger.append("sealed", "request", issued)
            key = issued["artifacts"]["sealed_request"]
            result = self.job("final", self.ledger.json(key), evaluator=True)
            self.commit(stage, {"final": result, "sealed_request": key})
        elif stage == "INDEPENDENT_REPRODUCTION":
            key = self.reproduce()
            passed = self.ledger.json(key)["matched"]
            self.commit(stage, {"reproduction": key}, gates={"G4": "PASS" if passed else "FAIL"})
            if not passed:
                self.termination("FAILED", "Independent replay mismatch")
        elif stage == "EVIDENCE_VERIFICATION":
            analysis, final_key = self.recompute()
            key = put(analysis)
            claim = claim_for(analysis, key, final_key)
            self.commit(stage, {"analysis": key, "claim": put(claim)},
                        gates={"G2": "PASS", "G3": "PASS", "G5": "PASS"},
                        metadata={"scientific_outcome": analysis["outcome"]})
        elif stage == "MANUSCRIPT_GENERATION":
            analysis = self.audit()["analysis"]
            tex = render_tex(analysis, self.sources())
            figure = render_figure(analysis)
            self.commit(stage, {"latex": self.ledger.put(tex.encode()), "figure": self.ledger.put(figure.encode())},
                        gates={"G6": "INCONCLUSIVE"})
        elif stage == "INDEPENDENT_PEER_REVIEW":
            report = assess(self.audit()["analysis"], {f"G{i}": self.gate(f"G{i}") for i in range(7)})
            self.commit(stage, {"reviews": put(report)}, gates={"G7": "INCONCLUSIVE"})
        elif stage == "REVISION":
            report = self.value("INDEPENDENT_PEER_REVIEW", "reviews")
            response = {"round": 1, "disposition": "editorial clarification",
                        "resolved": ["Explicitly label study as a single-simulator pilot."],
                        "open": [finding for review in report["reviewers"] for finding in review["findings"]
                                 if finding["severity"] != "minor"]}
            revised = render_tex(self.audit()["analysis"], self.sources(), revised=True)
            self.commit(stage, {"response": put(response), "latex": self.ledger.put(revised.encode())})
        elif stage == "HUMAN_APPROVAL":
            self.audit()
            self.commit(stage, {}, gates={"G8": "INCONCLUSIVE"})

    def parameters(self):
        training = self.value("DEVELOPMENT_EXPERIMENTS", "training")
        return {k: training[k] for k in ("parameters", "low_data_parameters")}

    def sources(self):
        sources = self.value("LITERATURE_DISCOVERY", "literature")["sources"]
        verify_sources(sources)
        return sources

    def recompute(self):
        expected = self.ref("PROTOCOL_DESIGN", "protocol_draft")
        if self.ref("PROTOCOL_FROZEN", "protocol") != expected:
            raise IntegrityError("Frozen protocol changed")
        if self.parameters() != self.value("CANDIDATE_FROZEN", "candidate"):
            raise IntegrityError("Frozen candidate changed")
        evaluation = self.event("SEALED_EVALUATION")["artifacts"]
        request = self.ledger.json(evaluation["sealed_request"])
        expected_request = {"job": "final", "seed": request["seed"],
                            "count": self.config["study"]["final_count"],
                            **self.value("CANDIDATE_FROZEN", "candidate")}
        if request != expected_request or request["seed"] < 2**62:
            raise IntegrityError("Invalid confirmatory request")
        starts = {e["name"]: e["payload"] for e in self.ledger.events("job_start")}
        for purpose, key in (("final", evaluation["final"]), (
            "reproduction", self.value("INDEPENDENT_REPRODUCTION", "reproduction")["result"]
        )):
            recorded = [e for e in self.ledger.events("job_end") if e["payload"]["purpose"] == purpose
                        and e["payload"]["status"] == "success"]
            if len(recorded) != 1:
                raise IntegrityError("Missing unique trusted execution")
            run = recorded[0]
            run_start = starts[run["name"]]["artifacts"]
            raw = self.ledger.json(run["payload"]["artifacts"]["stdout"])
            if (run["payload"]["artifacts"]["result"] != key or raw["result"] != self.ledger.json(key)
                or run_start["input"] != evaluation["sealed_request"]
                or run_start["source"] != self.ref("INITIALIZED", "source")):
                raise IntegrityError("Trusted execution provenance mismatch")
        replay = self.value("INDEPENDENT_REPRODUCTION", "reproduction")
        if replay["matched"] is not True or replay["result"] != evaluation["final"]:
            raise IntegrityError("Confirmatory reproduction differs")
        final = self.ledger.json(evaluation["final"])
        validation = self.value("DEVELOPMENT_VALIDATION", "validation")
        disjoint(self.value("DEVELOPMENT_EXPERIMENTS", "training")["data"], validation["data"], final["data"])
        analysis = analyze(final, validation, self.ledger.json(expected))
        if self.config["execution"]["simulator"] == "mujoco":
            analysis["simulator"] = "mujoco"
        return analysis, evaluation["final"]

    def audit(self):
        result = self.ledger.audit()
        stages = [e["name"] for e in self.ledger.events("stage")]
        ordered = stages[:-1] if stages and stages[-1] in TERMINAL - {"COMPLETE"} else stages
        if ordered != STAGES[:len(ordered)]:
            raise IntegrityError("Invalid recorded stage order")
        if "LITERATURE_DISCOVERY" in stages:
            self.sources()
        if "EVIDENCE_VERIFICATION" in stages:
            analysis, experiment = self.recompute()
            key = self.ref("EVIDENCE_VERIFICATION", "analysis")
            if analysis != self.ledger.json(key):
                raise IntegrityError("Stored metrics do not match raw experiment")
            validate_claim(self.value("EVIDENCE_VERIFICATION", "claim"), analysis, key, experiment)
            result["analysis"] = analysis
            for stage, revised in (("MANUSCRIPT_GENERATION", False), ("REVISION", True)):
                if stage in stages:
                    expected = render_tex(analysis, self.sources(), revised=revised).encode()
                    if expected != self.ledger.get(self.ref(stage, "latex")):
                        raise IntegrityError("Manuscript does not match verified evidence")
            if "MANUSCRIPT_GENERATION" in stages:
                expected = render_figure(analysis).encode()
                if expected != self.ledger.get(self.ref("MANUSCRIPT_GENERATION", "figure")):
                    raise IntegrityError("Figure does not match verified evidence")
            if "INDEPENDENT_PEER_REVIEW" in stages:
                expected = assess(analysis, {f"G{i}": self.gate(f"G{i}") for i in range(7)})
                if self.value("INDEPENDENT_PEER_REVIEW", "reviews") != expected:
                    raise IntegrityError("Reviewer record does not match the protected review rubric")
        return result

    def run(self, *, limit=None, unpause=False):
        if self.ledger.state() is None:
            raise ValueError("Initialize a campaign first")
        if unpause:
            self.ledger.append("control", "pause", {"paused": False})
        recover_interrupted_jobs(self.ledger)
        count = 0
        while self.ledger.state() not in TERMINAL | {"HUMAN_APPROVAL"}:
            pause = self.ledger.latest("control", "pause")
            if pause and pause["paused"]:
                break
            if limit is not None and count >= limit:
                break
            stage = STAGES[STAGES.index(self.ledger.state()) + 1]
            try:
                self.advance(stage)
            except BudgetExhausted as exc:
                self.termination("BUDGET_EXHAUSTED", str(exc))
            except LabFailed as exc:
                self.ledger.append("stage_retry", stage, {"message": str(exc)})
                if sum(e["name"] == stage for e in self.ledger.events("stage_retry")) >= 2:
                    self.termination("FAILED", str(exc))
                continue
            except (IntegrityError, ArithmeticError) as exc:
                self.termination("FAILED", str(exc))
            count += 1
        return self.ledger.state()

    def approve(self, signer, attested):
        if self.ledger.state() != "HUMAN_APPROVAL":
            raise IntegrityError("Campaign has not reached HUMAN_APPROVAL")
        self.audit()
        self.commit("COMPLETE", {"approval": self.ledger.object(
            {"signed_by": signer, "attested": attested})}, gates={"G8": "PASS"})
