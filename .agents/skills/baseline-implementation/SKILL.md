---
name: baseline-implementation
description: Implement fair reference methods. Use when implement fair reference methods is required in a scientific campaign.
---

# Implement fair reference methods

Use when the corresponding ASRH stage requests this work or a reviewer routes a finding to it.

## Inputs

Require baseline specification and candidate protocol.

## Allowed tools

Read campaign artifacts. Use the trusted ASRH workspace CLI when execution or verification is needed.

## Workflow and artifact

Use comparable inputs, data, preprocessing and tuning resources. Record deviations. Save `baseline-audit.json` as JSON. Include the input artifact hashes and source references.

## Validation and failure

Check every reference against its source and make conclusions only within the documented scope. Return `blocked` for missing inputs and `inconclusive` when the evidence cannot resolve the question. Preserve failures and unfavorable evidence.

## Output schema

Return an object with `status` (pass, fail, blocked or inconclusive), `input_refs` (array of strings), `limitations` (array of strings), and `result` (object with methods, parity_checks).

## Example

Train both fitted models on the same development units.

## Scientific limitation

An implemented baseline may differ from a published system.
