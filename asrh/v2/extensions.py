"""No plugin auto-loading or network access. Discovery never implies certification."""
from importlib.util import find_spec
from pathlib import Path
import shutil
from typing import Protocol

from ..ledger import digest
from .queue import Attempt


class WorkerTransport(Protocol):
    def claim(self, owner:str) -> Attempt | None: ...
    def heartbeat(self, a:Attempt) -> bool: ...
    def submit(self, a:Attempt, rows=None, failure=None) -> bool: ...


def plugins():
    modules = ("mujoco","torch","cadquery","rclpy","orchestrator")
    executables = ("FreeCADCmd","ccx","tectonic","gh","solidcraft")
    available = {m:find_spec(m) is not None for m in modules}
    available.update({m:bool(shutil.which(m)) for m in executables})
    return [dict(plugin_id=m, version=1, detected=v, permissions=[], status="UNVERIFIED",
                 security="no execution", checkpoint_support=False) for m,v in available.items()]


def cad_plan(manifest):
    """Subset of specCAD manifest, geometry only. Never emit physics assumptions."""
    parts = manifest["parts_specs"]
    if not parts:
        raise ValueError("Empty assembly")
    for p in parts:
        b = p["base"]
        if p["tier"] != "compiler_cpu" or b["shape"] != "tube" or not (0 < b["id"] < b["od"] and b["h"] > 0):
            raise ValueError("Unsupported CAD fixture")
    return dict(status="HOLD", backend="specCAD", export=["STEP","GLB"],
                required=["geometry","scale","frames","mass","center_of_mass","inertia_tensor",
                          "joint_axes","limits","collision","units"], physics_verified=False)


ROLES = {"PREFLIGHT":"experimental-design", "PROTOCOL_LOCKED":"scientific-programming",
         "DEVELOPMENT":"simulation-execution", "DEVELOPMENT_REVIEW":"reproducibility-auditing"}


def skills():
    result = []
    for file in sorted((Path(__file__).parents[2]/".agents/skills").glob("*/SKILL.md")):
        body = file.read_text(encoding="utf-8")
        def section(title):
            return body.partition("## "+title)[2].split("##")[0].strip()
        result.append(dict(skill_id=file.parent.name, version=digest(file.read_bytes()),
                           description=body.partition("description:")[2].split("\n")[0].strip(),
                           inputs=section("Inputs"), outputs=section("Output schema"),
                           allowed_stages=[k for k,v in ROLES.items() if v==file.parent.name],
                           required_permissions=[], dependencies=[], evaluation_status="NOT_RUN"))
    return result


def advise(q):
    with q.transaction():
        q.verify()
        role = ROLES.get(q.stage)
        if not role or role not in {s["skill_id"] for s in skills()}:
            raise ValueError("HOLD")
        stage = q.last("stage")
        if any(e["payload"]["parents"] == [stage["digest"]] for e in q.events("advice")):
            raise ValueError("No progress since previous advice")
        packet = dict(stage=q.stage, preflight=q.last("project")["payload"]["preflight"],
                      failed_attempts=len(q.events("failure")))
        recommendation = "inspect failures" if packet["failed_attempts"] else "review "+role
        q.record("advice", role, {"input":q.object(packet),"output":q.object(recommendation)},
                 [stage["digest"]], tokens=0, provider="offline-rule")
        return dict(proposal=recommendation, requires_human=True)
