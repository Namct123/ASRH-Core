---
name: simulation-execution
description: Execute a declared virtual experiment. Use when execute a declared virtual experiment is required in a scientific campaign.
---

# Execute a declared virtual experiment

Use when the corresponding ASRH stage requests this work or a reviewer routes a finding to it.

## Inputs

Require frozen request, worker identity and budget.

## Allowed tools

Read campaign artifacts. Use the trusted ASRH workspace CLI when execution or verification is needed.

## Workflow and artifact

Use trusted lab tooling, persist run start and outcome, hash output, and record errors. Save `run.json` as JSON. Include the input artifact hashes and source references.

## Validation and failure

Check every reference against its source and make conclusions only within the documented scope. Return `blocked` for missing inputs and `inconclusive` when the evidence cannot resolve the question. Preserve failures and unfavorable evidence.

## Output schema

Return an object with `status` (pass, fail, blocked or inconclusive), `input_refs` (array of strings), `limitations` (array of strings), and `result` (object with run_id, input_hash, output_hash).

## Example

Run matched simulation cases under a prespecified input shift.

## Scientific limitation

Simulation evidence applies to the specified simulator.
