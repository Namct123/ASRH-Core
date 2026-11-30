---
name: reproducibility-auditing
description: Replay core results independently. Use when replay core results independently is required in a scientific campaign.
---

# Replay core results independently

Use when the corresponding ASRH stage requests this work or a reviewer routes a finding to it.

## Inputs

Require frozen source, environment, request and tolerance.

## Allowed tools

Read campaign artifacts. Use the trusted ASRH workspace CLI when execution or verification is needed.

## Workflow and artifact

Run in a clean workspace and compare regenerated outputs to the frozen tolerance. Save `reproduction.json` as JSON. Include the input artifact hashes and source references.

## Validation and failure

Check every reference against its source and make conclusions only within the documented scope. Return `blocked` for missing inputs and `inconclusive` when the evidence cannot resolve the question. Preserve failures and unfavorable evidence.

## Output schema

Return an object with `status` (pass, fail, blocked or inconclusive), `input_refs` (array of strings), `limitations` (array of strings), and `result` (object with environment, matched).

## Example

Replay a confirmatory worker and compare canonical result hashes.

## Scientific limitation

Same-source replay leaves implementation independence unresolved.
