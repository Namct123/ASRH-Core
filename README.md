<p align="center">
  <img src="docs/assets/asrh-logo.svg" alt="ASRH Core" width="96" height="96" />
</p>

<h1 align="center">ASRH Core</h1>

<p align="center">
  <strong>Autonomous Scientific Research Harness</strong><br />
  Plan a study with AI, run a controlled experiment and trace each result back to its inputs.
</p>

<p align="center">
  <a href="https://github.com/Namct123/ASRH-Core/actions/workflows/check.yml"><img src="https://github.com/Namct123/ASRH-Core/actions/workflows/check.yml/badge.svg?branch=main" alt="Core checks" /></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/Python-3.11%2B-2563EB" alt="Python 3.11+" /></a>
  <a href="docs/RESEARCH_SKILLS.md"><img src="https://img.shields.io/badge/Research%20skills-28-087D92" alt="28 research skills" /></a>
  <a href="#quick-start"><img src="https://img.shields.io/badge/Mode-offline%20first-0F172A" alt="Offline first" /></a>
  <a href="#roadmap"><img src="https://img.shields.io/badge/Status-development-64748B" alt="In development" /></a>
</p>

<p align="center">
  <strong>English</strong> · <a href="README.vi.md">Tiếng Việt</a><br />
  <a href="#quick-start">Quick Start</a> ·
  <a href="docs/README.md">Documentation</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#examples">Examples</a> ·
  <a href="#research-skills">Research Skills</a> ·
  <a href="#roadmap">Roadmap</a>
</p>

## Overview

ASRH Core is a local-first Python framework for researchers and engineers who need to explain how a computational result was obtained. It keeps the question, protocol, worker code, inputs and recorded outputs connected, even when a run is interrupted. Optional AI agents propose hypotheses and challenge interpretations against source passages. Researchers decide which assumptions to accept, which code to trust and whether to proceed. The Evidence Ledger records attempts and artifact hashes so a reviewer can trace a claim back to its measurements. A replay can then check whether the same implementation reproduces those measurements in a fresh workspace.

## Highlights

- **Plan from sources.** Search a local catalog or opt into Crossref and OpenAlex. Keep the responses for offline inspection.
- **Challenge a claim.** Compare individual sentences with cited passages, search for counterevidence and inspect disagreements between local models.
- **Freeze the experiment.** Check the metric, units, cases, worker and budget before execution.
- **Resume interrupted work.** SQLite persists attempts, leases and committed results. The supervisor sends heartbeats and records available CPU and memory measurements.
- **Estimate an effect.** Compare paired observations or independent groups with permutation tests and bootstrap intervals.
- **Audit the result.** Verify the SHA-256 hash chain, follow parent events and compare raw results with a replay.

## ASRH in Action

**Does damping reduce displacement after two seconds?** The offline demo compares three virtual trajectories with an analytical solution. It deliberately interrupts one attempt. The dashboard shows three completed jobs, one interruption and no failed jobs.

[![Local oscillator dashboard showing three completed jobs and the final displacement for each damping level](docs/assets/screenshots/dashboard.png)](docs/assets/screenshots/dashboard.png)

[Inspect the evidence view](docs/assets/screenshots/evidence.png) · [View the statistical experiment](docs/assets/screenshots/experiment.png) · [Read the generated report](docs/assets/screenshots/report.png)

The dashboard currently uses Vietnamese labels. All screenshots show synthetic data. [Run this demo](#quick-start) or [inspect the recorded example](docs/DEMO.md).

## Quick Start

### Requirements and installation

Use Git and Python **3.11 or later**. Run from the checkout root so the CLI can find the examples and skill files. After cloning, the core demo uses the standard library and runs offline without a GPU or credentials.

```bash
git clone https://github.com/Namct123/ASRH-Core.git
cd ASRH-Core
python -m venv .venv
```

Activate the environment with `.\.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` in Bash. On systems where Python 3 is named `python3`, use it to create the environment.

### Run an offline demo and verify evidence

```bash
python -m asrh v2 doctor
python -m asrh v2 demo --project demo1
python -m asrh v2 evidence verify --project demo1
python -m asrh v2 dashboard --project demo1
```

Look for `"matched": true` in the demo output. Verification returns a `journal_head` and an artifact reference count. Open **`http://127.0.0.1:8766`** on the same computer while the last command is running. Stop the read-only server with Ctrl+C.

Use a **new project ID** to run another demo. Reuse `demo1` to inspect the existing one. Reports and `reproduction.zip` live in `.asrh/v2/projects-v2/demo1/`. PDF generation is optional and requires a working cached Tectonic installation and fonts. [Setup and troubleshooting](docs/DEMO.md)

## Architecture

### System architecture

The planner and execution runtime have **separate journals**. A researcher reviews the exact proposal, exports an approved protocol and supplies a reviewed worker. The built-in demo enters the runtime directly.

```mermaid
flowchart TB
    R[Researcher] --> C[Python CLI]
    C --> P[Research planner]
    S[Local sources] --> P
    AI[Local AI] --> P
    P --> H[Human review]
    H -. Manual handoff .-> V[Preflight and lock]
    C --> V
    V --> Q[SQLite job queue]
    Q --> W[Worker process]
    W --> A[Controller analysis]
    A --> E[Execution ledger]
    E --> D[Dashboard]
    E --> F[Report and replay]
```

### Research lifecycle

| Step | Responsibility |
| --- | --- |
| 1–2 · Question and sources | **Human + assisted.** Define the scope, collect literature and check access rights. |
| 3–4 · Hypotheses and design | **Assisted.** Compare alternatives, select a metric and define the independent unit. |
| 5–6 · Validation and authorization | **Automatic checks + human decision.** Inspect preflight, review code and authorize the run. Planner export requires explicit approval. |
| 7–8 · Execution and analysis | **Automated after launch.** Process registered cases and derive statistics from recorded results. |
| 9–10 · Claims and reproduction | **Shared.** Verify links, replay the package and review the scientific meaning before reporting. |

### Experiment execution and recovery

```mermaid
stateDiagram-v2
    [*] --> QUEUED
    QUEUED --> RUNNING
    RUNNING --> CHECKPOINTED
    CHECKPOINTED --> RESULT_READY
    RUNNING --> RESULT_READY
    RESULT_READY --> COMPLETED
    RUNNING --> RETRY_PENDING
    CHECKPOINTED --> RETRY_PENDING
    RETRY_PENDING --> RUNNING
    RUNNING --> FAILED
    CHECKPOINTED --> FAILED
    QUEUED --> CANCELLED : Archive
    COMPLETED --> [*]
    FAILED --> [*]
    CANCELLED --> [*]
```

Each attempt has an ID and an expiring lease. Heartbeats extend the lease within the deadline. The oscillator can resume from a compatible checkpoint. A custom Python case may need to restart from its input. Recovery can apply a staged result or retry an eligible interruption. The diagram shows one archive path for clarity. Archiving cancels every unfinished job except those already marked `FAILED`.

A worker may repeat a calculation interrupted before commit. The controller rejects stale or duplicate submissions and checks for duplicate applied results. Reserved CPU time is a budget charge. Measured CPU and peak resident memory describe the child process when available. [Recovery details](docs/v2/CHECKPOINT_RECOVERY.md)

### Evidence provenance

```mermaid
flowchart TB
    P[Question and protocol] --> J[Registered cases]
    I[Inputs and worker identity] --> J
    J --> T[Attempt and reservation]
    T --> X[Raw result]
    X --> M[Metrics]
    M --> C[Recorded claim]
    C --> D[Development decision]
    D --> R[Report receipt]
    D --> B[Replay receipt]
```

This diagram follows data dependencies. Journal events link to parents and content-addressed artifacts. A protocol may identify a built-in worker or bind the source of a custom worker. Planning revisions retain the earlier review hash. [Trace a result from the command line](docs/DEMO.md#trace-a-result).

## Research Capabilities

| Area | What you can inspect |
| --- | --- |
| [Literature research](docs/v2/RESEARCH_PLANNER.md) | Local or network metadata snapshots, provider errors and candidate gaps. A title match alone cannot establish novelty. |
| [Hypothesis development](docs/v2/FULLTEXT_PLANNER.md) | A proposed comparison, competing explanation, measurable outcome and falsifier. |
| [Multi-role deliberation](asrh/planning/deliberation.py) | Five separate Ollama calls for topic analysis, synthesis, proposal, skepticism and methods review. They share a model. |
| [Claim verification and revision](docs/v2/REVISION.md) | Original sentences, page offsets, proposed corrections, unresolved claims and the revised design. |
| [Multi-model challenge](docs/v2/CHALLENGE.md) | Separate local classifiers, counterpassages, bounded revisions, ties and pairwise reasons for review priority. |
| [Experimental design](docs/v2/CUSTOM_EXPERIMENTS.md) | One endpoint, a paired or independent design, a fixed analysis plan and a trusted Python worker. |
| [Execution and recovery](docs/v2/WORKER_GUIDE.md) | Attempts, failures, deadlines, reservations and resource measurements. |
| [Statistical analysis](asrh/v2/inference.py) | Candidate minus baseline, permutation p-value, bootstrap interval and development decision. |
| [Reproduction and reporting](asrh/v2/demo.py) | A replay manifest, raw result hashes and a report derived from verified measurements. |

## Research Skills

The [28 skill files](docs/RESEARCH_SKILLS.md) describe inputs, permitted work, outputs and limitations. Codex can reuse these instructions from the checkout. Run `python -m asrh v2 skills list` to inspect the registry and file hashes. The v2 adviser maps four stages to skills. Listing a skill does not execute or certify it.

| Category | Purpose | Skills |
| --- | --- | ---: |
| [Literature](docs/RESEARCH_SKILLS.md#literature) | Find and screen papers | 3 |
| [Hypotheses](docs/RESEARCH_SKILLS.md#hypotheses) | Propose, challenge and rank | 5 |
| [Design](docs/RESEARCH_SKILLS.md#design) | Specify controls and ablations | 3 |
| [Modeling](docs/RESEARCH_SKILLS.md#modeling) | Define assumptions and check units | 4 |
| [Computation](docs/RESEARCH_SKILLS.md#computation) | Implement and test simulations | 3 |
| [Statistics](docs/RESEARCH_SKILLS.md#statistics) | Estimate effects and uncertainty | 2 |
| [Audit](docs/RESEARCH_SKILLS.md#audit) | Trace claims and replay results | 4 |
| [Review and writing](docs/RESEARCH_SKILLS.md#review-and-writing) | Review, illustrate and revise | 4 |

## Research Integrity

**Integrity** checks whether the journal and referenced bytes still agree. **Reproducibility** checks a rerun with the same source and environment. **Scientific validity** requires a defensible design, appropriate controls and justified assumptions. **Independent replication** requires separate evidence or implementation and remains a research responsibility.

Keep failed attempts and negative results. Choose the replication unit before estimating uncertainty and check exchangeability before interpreting a permutation test. A virtual trajectory alone provides no physical validation. [Scientific integrity guide](docs/v2/SCIENTIFIC_INTEGRITY.md)

## Technology Stack

| Layer | Technology | Role |
| --- | --- | --- |
| Core | Python 3.11+, argparse, subprocess | CLI and supervised local workers |
| Persistence | SQLite, SHA-256, files | Job state, journal and artifacts |
| Statistics | Python standard library | Resampling and permutation tests |
| Dashboard | Python HTTP server, HTML | Read-only loopback snapshot |
| Reports | Markdown, CSV, JSON, ZIP | Local review and replay |
| Optional | Tectonic, pypdf | PDF output and text extraction |
| Optional local AI | Ollama, ONNX Runtime, tokenizers, NumPy | Role prompts and sentence-pair classification |
| External, opt-in | Crossref, OpenAlex, authenticated Codex CLI | Metadata or remote agent review |
| Validation | unittest, GitHub Actions | Windows and Linux checks |

## Examples

| Example | Method | Requirements |
| --- | --- | --- |
| [Virtual oscillator](examples/v2/oscillator.json) | RK4 against an analytical solution | Core |
| [Classification](examples/p21/ml.py) | Nearest centroid vs. majority class | Trusted Python |
| [Compression](examples/p21/compression.py) | Compare raw bytes and zlib | Trusted Python |
| [Solar energy](examples/p21/solar.py) | Compare modeled yield across two groups of days | Trusted Python |
| [Research planning](docs/v2/RESEARCH_PLANNER.md) | Offline title screening | Core |
| [Full texts](docs/v2/FULLTEXT_PLANNER.md) | Five roles over local passages | Ollama, PDF extra for PDFs |
| [Revision](docs/v2/REVISION.md) | Check a local brief against two texts | Core for plain text |
| [Challenge](docs/v2/CHALLENGE.md) | Rank P4.3 proposals | NLI extra and local checkpoints |
| [Recovery](docs/DEMO.md#recovery-benchmark) | Restart after a controlled interruption | Core |

<details>
<summary>Run the synthetic classification experiment</summary>

Read the [protocol](examples/p21/ml.json) and [worker](examples/p21/ml.py) first. Only run code you trust.

```bash
python -m asrh v2 protocol preflight --file examples/p21/ml.json --worker examples/p21/ml.py
python -m asrh v2 experiment run --file examples/p21/ml.json --worker examples/p21/ml.py --trusted-python --project trial-ml
python -m asrh v2 evidence verify --project trial-ml
```

The worker reads one JSON case from stdin and writes one JSON observation to stdout. The controller computes the statistics. To extend the framework, copy an [example pair](examples/p21/README.md), define a new measurement and validate it with preflight.

</details>

## Development and Validation

[Compare claim reviewers](docs/v2/QUALITY_BENCHMARK.md) on 216 synthetic cases across engineering, quantitative economics and logistics. Inspect gains, regressions and source-linked corrections offline.

```bash
python -m unittest discover -s tests -v
python -m scripts.verify_v2_local
python -m asrh v2 benchmark run --project recovery-demo
python -m asrh v2 evidence verify --project recovery-demo
```

The [CI matrix](.github/workflows/check.yml) runs the unit suite on Ubuntu and Windows with Python 3.11 and 3.13. The additional local probes and restart benchmark are separate. [Reproduced benchmark, environment and limits](docs/DEMO.md#recovery-benchmark)

## Repository Structure

```text
.agents/skills/   Research instructions
asrh/
  planning/       Proposals, critique and ranking
  v2/             Protocols, queue, analysis and reports
  workflows/      Study, literature and simulation workflows
  ledger.py       Evidence storage and journal
configs/          Local workflow configurations
docs/             Guides and visual assets
examples/         Protocols, inputs and workers
scripts/          Local helpers and validation probes
tests/            Unit and integration checks
AGENTS.md         Research and maintenance rules
```

## Security and Trust Model

- **Trust the worker before running it.** It runs with your account privileges. A temporary directory, isolated interpreter and reduced environment do not prevent file or network access.
- **Treat sources and model outputs as data.** Keep secrets out of prompts, protocols and artifacts. Only send authorized material to external providers.
- **Keep the dashboard local.** Do not expose its read-only HTTP endpoint through a public proxy. Review replay archives before sharing or executing them.
- **Protect the audit trail.** Store a verified journal head independently to detect wholesale replacement. Hashes do not authenticate reviewers. [Security model](docs/v2/SECURITY_MODEL.md)

## Limitations

The runtime supports bounded development experiments. Live evaluator isolation is unverified. The supervisor has no operating-system CPU hard cap. Replay assumes a compatible environment. Local classifiers can share biases, and a retrieval miss cannot establish novelty. [Known limitations](docs/v2/KNOWN_LIMITATIONS.md)

## Roadmap

| Status | Scope |
| --- | --- |
| Available today | Local planning, trusted workers, restart checks, offline verification and replay |
| In development | Multi-model evidence assessment, local advisory roles and a read-only dashboard with limited views |
| Planned directions | Stronger isolation, authenticated review and broader recovery testing. Timing and scope remain open. |

See the [project roadmap](docs/v2/ROADMAP.md). Plugin detection and the [specCAD manifest check](docs/v2/SPECCAD_INTEGRATION.md) do not establish a validated CAD-to-simulation workflow.

## Documentation

[Documentation hub](docs/README.md) · [CLI reference](docs/v2/CLI_REFERENCE.md) · [Custom experiments](docs/v2/CUSTOM_EXPERIMENTS.md) · [Earlier campaign and Codex commands](docs/CLASSIC.vi.md)

## Contributing

Read [AGENTS.md](AGENTS.md) and the [developer guide](docs/v2/DEVELOPER_GUIDE.md). Include a small synthetic reproducer and the checks you ran. Keep credentials, private datasets and research workspaces out of changes.

## Citation

When reporting work that used ASRH Core, identify the [repository](https://github.com/Namct123/ASRH-Core), the exact commit, the protocol and the environment. Cite the underlying papers and datasets separately.

## License

A reuse license has not yet been selected for this repository.
