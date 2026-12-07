"""Deterministic reviewer checks, LaTeX and SVG derived from verified metrics."""

import math

RUBRIC = {
    "novelty": 15, "mathematical_correctness": 10, "physical_correctness": 10,
    "experimental_design": 10, "baselines_and_ablation": 10, "statistical_validity": 10,
    "reproducibility": 10, "claim_evidence_alignment": 10, "generalizability": 5,
    "significance": 5, "presentation": 5,
}

ASSIGNMENTS = {
    "novelty": ("novelty", "significance"),
    "technical": ("mathematical_correctness", "physical_correctness"),
    "methodology": ("experimental_design", "baselines_and_ablation", "statistical_validity"),
    "reproducibility": ("reproducibility", "generalizability"),
    "integrity": ("claim_evidence_alignment", "presentation"),
}

CHECKS = {
    "novelty": (.26, "G0", "Curated sources leave novelty unresolved.", "Search and compare relevant literature."),
    "significance": (.4, "G0", "The comparison has pilot scope.", "Establish relevance on a representative task."),
    "mathematical_correctness": (.7, "G1", "Numerical identities cover a limited set of cases.", "Document broader limits and dimensional assumptions."),
    "physical_correctness": (.5, "G1", "Contact and inertia are reduced-order approximations.", "Validate against an independent dynamics model or hardware."),
    "experimental_design": (.8, "G2", "Parameter shifts co-vary by design.", "Isolate factors in a follow-up protocol."),
    "baselines_and_ablation": (.7, "G2", "Only fixed nuisance settings are evaluated.", "Evaluate a comparable, prespecified tuning budget."),
    "statistical_validity": (.75, "G3", "The pilot uses small trajectory strata.", "Increase sample size in a prospective follow-up."),
    "reproducibility": (.7, "G4", "Replay uses the same implementation and interpreter build.", "Obtain reviewer-owned replay with a separately provisioned runtime."),
    "generalizability": (.4, "G4", "Shift is sampled from one model family.", "Evaluate transfer with a distinct simulator."),
    "claim_evidence_alignment": (1, "G5", "The central claim is checked against raw artifacts.", "Retain immutable links in any revision."),
    "presentation": (.6, "G6", "Pilot context should be prominent at first reading.", "State pilot scope in the abstract."),
}


def assess(analysis, gates):
    reviews = []
    for reviewer, fields in ASSIGNMENTS.items():
        findings = []
        for field in fields:
            fraction, gate, weakness, action = CHECKS[field]
            score = int(RUBRIC[field] * fraction) if gates[gate] != "FAIL" else 0
            findings.append({
                "criterion": field, "score": score, "maximum": RUBRIC[field],
                "confidence": "high" if field == "claim_evidence_alignment" else "limited",
                "evidence": [gate, "EVIDENCE_VERIFICATION"],
                "weakness": weakness, "required_revision": action,
                "severity": "major" if field in ("novelty", "physical_correctness") else "minor",
                "unresolved_uncertainty": weakness,
            })
        reviews.append({"reviewer": reviewer, "mode": "independent deterministic checklist",
                        "findings": findings})
    total = sum(f["score"] for row in reviews for f in row["findings"])
    return {"criterion_weights": RUBRIC, "reviewers": reviews, "total": total,
            "meta_review": {"recommendation": "internal pilot only",
                            "scientific_outcome": analysis["outcome"],
                            "unresolved": "Novelty and independent expert review."},
            "calibration": "Unvalidated internal engineering rubric"}


def f(number):
    if not math.isfinite(number):
        raise ValueError("Cannot publish a non-finite number")
    return f"{number:.4f}"


def render_tex(analysis, literature, revised=False):
    rows = []
    for name, means in analysis["model_means"].items():
        values = [means[k] for k in ("position_m", "heading_rad", "velocity_m_s", "endpoint_m")]
        values += [analysis["out_of_distribution_position_m"][name], analysis["low_data_position_m"][name]]
        rows.append(name.capitalize() + " & " + " & ".join(map(f, values)) + r" \\")
    table = "\n".join(rows)
    lower, upper = map(f, analysis["interval_m"])
    intro = ("This single-simulator pilot compares " if revised else "This study compares ")
    references = "\n".join(r"\bibitem{" + source["id"] + "} "
                           + source["title"] + " (" + str(source["year"]) + "). DOI "
                           + r"\texttt{" + source["doi"] + "}."
                           for source in literature)
    bars = "\n".join(name.capitalize() + r" & \rule{" + f(means["position_m"] /
                      max(row["position_m"] for row in analysis["model_means"].values()) * 90)
                     + r"mm}{2mm} & " + f(means["position_m"]) + r" \\"
                     for name, means in analysis["model_means"].items())
    coverage = analysis["coverage"]
    tex = rf"""\documentclass[11pt]{{article}}
\title{{Hybrid residual dynamics for a differential-drive robot under synthetic wheel-ground shifts}}
\author{{}}
\date{{}}
\begin{{document}}
\maketitle
\begin{{abstract}}
{intro} four analytical predictors in open-loop virtual trajectories. The frozen final set
contains {analysis["trajectories"]} trajectories. Identified physics minus hybrid position RMSE
was {f(analysis["effect_m"])} m, with a paired stratified bootstrap interval of
[{lower}, {upper}] m. The prespecified hypothesis decision was \emph{{{analysis["outcome"]}}}.
\end{{abstract}}

\section{{Introduction and related work}}
Differential-drive dynamics identification has been studied with simulation and laboratory
measurements \cite{{identification2023}}. Low-traction odometry calibration has also been
studied on arbitrary paths \cite{{odometry2024}}. This pilot asks how an identified model
and a neural residual predictor compare under a fixed virtual distribution shift.
The focused source comparison leaves novelty unresolved.

\section{{Problem formulation and methodology}}
If $u_L$ and $u_R$ are wheel rim speeds and $b$ is track width, the no-slip planar body speeds
are $v=(u_R+u_L)/2$ and $\omega=(u_R-u_L)/b$. For a constant body twist over a period $h$,
the planar displacement has magnitude $vh\,\mathrm{{sinc}}(\omega h/2)$ along the midpoint heading.
The truth simulator applies first-order motor relaxation, a slip attenuation depending on
friction and speed, and load-dependent relaxation of body velocity. The models share the
kinematic update and the same motor-state approximation. The neural baseline uses fixed tanh
features and a learned ridge readout. The hybrid learns the residual relative to nominal
body velocity. The identified baseline fits a ridge readout on physically structured features.

\section{{Experimental setup}}
The frozen protocol assigns the primary contrast to trajectory position RMSE.
Nominal data train each fitted readout with the same fixed penalty and no tuning trials.
Validation and confirmatory data come from separate RNG streams with equal nominal and
shifted strata. The shift changes friction, payload, motor relaxation, and sensor noise
jointly. Predictors consume commands and their own estimated state at rollout.
The paired bootstrap resamples whole trajectories within strata to report a 95\% interval.
The frozen practical threshold is {f(analysis["threshold_m"])} m.

\section{{Results, ablation and robustness}}
\begin{{table}}[ht]
\centering
\small
\caption{{Mean trajectory position RMSE in metres, heading RMSE in radians,
forward-speed RMSE in metres per second, endpoint distance, shifted position RMSE and
low-data position RMSE.}}
\begin{{tabular}}{{lrrrrrr}}
Model & Pos. & Head. & Speed & End & Shift & Low-data \\
\hline
{table}
\end{{tabular}}
\end{{table}}
\begin{{figure}}[ht]
\centering
\begin{{tabular}}{{llr}}
{bars}
\end{{tabular}}
\caption{{Mean final trajectory position RMSE in metres.}}
\end{{figure}}
The validation residual radius was {f(analysis["calibration_radius_m"])} m.
Observed nominal and shifted coverage fractions were {f(coverage["false"])} and
{f(coverage["true"])}. These are descriptive pilot estimates. The low-data column
uses only the prespecified training subset. Shift and ablation metrics are secondary.

\section{{Discussion and threats to validity}}
The main comparison applies to a mixture drawn from a single synthetic simulator.
The reduced-order contact and noise models, coupled shifts, fixed training procedure,
small pilot strata, and brief rollout horizons limit interpretation. Distribution shift
can affect residual coverage. Identical replay in a fresh process uses the same source
and runtime build. This study includes no real-robot data.

\section{{Conclusion}}
Under the frozen result rule, the virtual primary effect was classified as
\emph{{{analysis["outcome"]}}}. Transfer to hardware and independent simulator validation
remain open.

\section*{{Data and code availability}}
The accompanying research package contains the frozen protocol, candidate parameters,
evaluation data, simulator source, analysis, replay records and reviewer findings.
\section*{{AI assistance disclosure}}
Codex contributed to software implementation and research packaging. The harness used
deterministic offline discovery and evidence checks to generate this draft.
Human review remains pending.
\begin{{thebibliography}}{{9}}
{references}
\end{{thebibliography}}
\end{{document}}
"""
    if analysis.get("simulator") == "mujoco":
        tex = tex.replace(
            "The truth simulator applies first-order motor relaxation, a slip attenuation depending on\n"
            "friction and speed, and load-dependent relaxation of body velocity.",
            "The MuJoCo plant integrates a free rigid chassis with hinged driven wheels, ground contact,\n"
            "a caster contact and torque-limited velocity feedback. Friction and chassis mass vary by scenario.")
        tex = tex.replace("The reduced-order contact and noise models", "The simulated contact and noise models")
    return tex


def render_figure(analysis):
    values = analysis["model_means"]
    maximum = max(row["position_m"] for row in values.values()) or 1
    marks = []
    for index, (name, row) in enumerate(values.items()):
        y = 64 + index * 38
        width = row["position_m"] / maximum * 294
        marks.append(f'<text x="20" y="{y+15}">{name.capitalize()}</text>'
                     f'<rect x="125" y="{y}" width="{width:.2f}" height="21" fill="#22766f"/>'
                     f'<text x="{134+width:.2f}" y="{y+15}">{f(row["position_m"])}</text>')
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 520 234" role="img">'
            '<title>Mean final trajectory position error</title>'
            '<rect width="520" height="234" fill="#fff"/>'
            '<g font-family="sans-serif" font-size="14" fill="#14232d">'
            '<text x="20" y="31" font-size="18">Mean trajectory position RMSE (m)</text>'
            + "".join(marks) + '</g></svg>\n')
