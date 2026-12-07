"""Offline research providers, curated literature and bounded hypothesis tournament."""

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Protocol

from .ledger import IntegrityError

LITERATURE = Path(__file__).with_name("literature.json")
ROLES = (
    "literature", "gap", "generation", "reflection", "ranking", "evolution", "proximity",
    "meta_review", "physics", "mathematics", "experimental_design", "baseline_selection",
    "statistical_planning", "scientific_coding", "simulation", "optimization",
    "experiment_execution", "resource_management", "falsification", "statistics",
    "mathematical_verification", "physics_validation", "reproduction", "integrity",
    "scientific_writer", "figure_generation", "table_generation", "citation_verification",
    "manuscript_consistency", "novelty_reviewer", "technical_reviewer",
    "methodology_reviewer", "reproducibility_reviewer", "integrity_reviewer", "meta_reviewer",
)


@dataclass(frozen=True)
class AgentInput:
    role: str
    stage: str
    public_context: dict


class Provider(Protocol):
    def respond(self, request: AgentInput) -> dict: ...


class OfflineProvider:
    def respond(self, request):
        if request.role == "literature":
            return {"mode": "curated offline sources", "query": "differential drive dynamics identification wheel slip odometry",
                    "sources": json.loads(LITERATURE.read_text(encoding="utf-8"))}
        if request.role == "gap":
            return {"question": "Does a residual dynamics model improve multi-step pose prediction "
                    "against identified physics under synthetic wheel-ground shifts?",
                    "prior_comparison": "Prior identification and slip-calibration results motivate the comparison.",
                    "novelty": "INCONCLUSIVE", "search_limits": "Curated primary sources only. No systematic novelty review."}
        if request.role == "generation":
            return {"candidates": [
                {"id": "H1", "statement": "Residual learning improves trajectory position RMSE over identified physics.",
                 "falsifiable": True, "feasible": True, "metric": "position_m"},
                {"id": "H2", "statement": "Residual learning improves heading prediction over identified physics.",
                 "falsifiable": True, "feasible": True, "metric": "heading_rad"},
                {"id": "H3", "statement": "Residual learning generalizes to physical robots.",
                 "falsifiable": True, "feasible": False, "metric": "hardware"},
            ]}
        raise ValueError(f"Offline provider has no handler for {request.role}")


def tournament(candidates):
    priorities = {"position_m": 3, "heading_rad": 2, "hardware": 0}
    unique = {entry["metric"]: entry for entry in reversed(candidates)}
    reviewed = [{**entry, "priority": priorities[metric] if entry["feasible"] else 0,
                 "critique": "Requires an unseen scenario split." if entry["feasible"]
                 else "Requires physical hardware data."} for metric, entry in unique.items()]
    ranked = sorted(reviewed, key=lambda row: (-row["priority"], row["id"]))
    pairs = [{"pair": [a["id"], b["id"]], "preferred": a["id"],
              "reason": "Feasibility and prespecified pose-prediction priority"}
             for i, a in enumerate(ranked) for b in ranked[i + 1:]]
    return {"ranking": ranked, "pairwise": pairs, "duplicates": len(candidates) - len(unique),
            "selected": ranked[0]["id"],
            "evolution": "Scope H1 to an equally weighted nominal/shifted virtual population "
                         "and freeze a practically relevant minimum effect.",
            "interpretation": "Priority signals for an internal pilot."}


def verify_sources(sources):
    # Reference snapshot verified against the publisher metadata during the upstream audit.
    known = json.loads(LITERATURE.read_text(encoding="utf-8"))
    if sources != known:
        raise IntegrityError("Citation fails the verified source snapshot")
    return [row["id"] for row in sources]
