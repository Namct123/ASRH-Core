---
name: scientific-programming
description: Implement a reproducible scientific computation. Use when implement a reproducible scientific computation is required in a scientific campaign.
---

# Implement a reproducible scientific computation

Use when the corresponding ASRH stage requests this work or a reviewer routes a finding to it.

## Inputs

Require protocol, algorithm specification and tool contract.

## Allowed tools

Read campaign artifacts. Use the trusted ASRH workspace CLI when execution or verification is needed.

## Workflow and artifact

Implement input validation, explicit seeds, invariants and provenance capture. Save `implementation.json` as JSON. Include the input artifact hashes and source references.

## Validation and failure

Check every reference against its source and make conclusions only within the documented scope. Return `blocked` for missing inputs and `inconclusive` when the evidence cannot resolve the question. Preserve failures and unfavorable evidence.

## Output schema

Return an object with `status` (pass, fail, blocked or inconclusive), `input_refs` (array of strings), `limitations` (array of strings), and `result` (object with source, tests).

## Example

Use a fixed seed for simulator regression fixtures.

## Scientific limitation

Source correctness still requires domain validation.
