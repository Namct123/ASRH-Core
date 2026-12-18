![ASRH Core. Plan, execute, verify and reproduce](assets/asrh-banner.svg)

# Documentation

[English overview](../README.md) · [Tổng quan tiếng Việt](../README.vi.md) · [Research skills](RESEARCH_SKILLS.md)

Start with a synthetic run, then choose a workflow. Most detailed v2 guides are in Vietnamese. The English [worked example](DEMO.md) follows a real run through verification and replay.

## Getting started

| Goal | Guide |
| --- | --- |
| Run the first project | [Quick Start](../README.md#quick-start) · [Windows setup](v2/WINDOWS_SETUP.md) · [Offline demo](v2/GETTING_STARTED.md) |
| Understand the interfaces | [CLI](v2/CLI_REFERENCE.md) · [Runtime commands](../asrh/v2/cli.py) · [Workflow guide](asrh-core-local.md) |
| Find earlier commands | [Classic campaigns and Codex](CLASSIC.vi.md) · [Migration](v2/MIGRATION.md) |
| Inspect a run | [Dashboard](v2/DASHBOARD_GUIDE.md) · [Troubleshooting](v2/TROUBLESHOOTING.md) |

## Research planning and AI agents

| Stage | Guide | Boundary |
| --- | --- | --- |
| P4.1 | [Metadata and proposal review](v2/RESEARCH_PLANNER.md) | Local catalog by default |
| P4.2 | [Full-text deliberation](v2/FULLTEXT_PLANNER.md) | Scoped passages and one local model |
| P4.3 | [Claim checks and revision](v2/REVISION.md) | Proposed corrections need review |
| P4.4 | [Panel and ranking](v2/CHALLENGE.md) | Advisory only |
| Skills | [Catalog](RESEARCH_SKILLS.md) · [Agent system](v2/AGENT_SYSTEM.md) | Read each skill's declared inputs |

## Experiment execution and statistics

- [Runtime guide](v2/USER_GUIDE.md) and [workflow engine](v2/WORKFLOW_ENGINE.md) cover the built-in path. For schema 2, use [custom experiments](v2/CUSTOM_EXPERIMENTS.md).
- [Protocol preflight](v2/PROTOCOL_PREFLIGHT.md) · [Worker guide](v2/WORKER_GUIDE.md) · [Example designs](../examples/p21/README.md) · [Statistical implementation](../asrh/v2/inference.py).
- [Checkpoint recovery](v2/CHECKPOINT_RECOVERY.md) · [Worker supervision](v2/P1_1_ACCEPTANCE.md) · [Restart benchmark](DEMO.md#recovery-benchmark).

## Evidence and verification

- [Claim review benchmark](v2/QUALITY_BENCHMARK.md) · Compare reviewers, inspect regressions and replay votes offline.
- [Evidence Ledger](v2/EVIDENCE_LEDGER.md) · [Trace an event](DEMO.md#trace-a-result) · [Report generation](v2/PUBLICATION_ENGINE.md).
- [Scientific integrity](v2/SCIENTIFIC_INTEGRITY.md) · [Research constitution](v2/RESEARCH_CONSTITUTION.md) · [Evaluation isolation](v2/EVALUATION_ISOLATION.md).
- [Security model](v2/SECURITY_MODEL.md) · [Known limitations](v2/KNOWN_LIMITATIONS.md). Check these before adding code or real development data.

## Architecture, development and integrations

- [Architecture diagrams](../README.md#architecture) · [Runtime structure](v2/ARCHITECTURE.md) · [Design decisions](v2/DESIGN_DECISIONS.md).
- [Developer guide](v2/DEVELOPER_GUIDE.md) · [API reference](v2/API_REFERENCE.md) · [Tests](../tests/) · [Project rules](../AGENTS.md).
- [Extension interface](v2/PLUGIN_DEVELOPMENT.md) · [specCAD scope](v2/SPECCAD_INTEGRATION.md) · [Roadmap](v2/ROADMAP.md).
- [Documentation design and maintenance](README_DESIGN.md).
