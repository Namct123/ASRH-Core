---
name: experimental-design
description: Design a frozen confirmatory protocol. Use when design a frozen confirmatory protocol is required in a scientific campaign.
---

# Design a frozen confirmatory protocol

Use when the corresponding ASRH stage requests this work or a reviewer routes a finding to it.

## Inputs

Require hypotheses, baseline candidates and budget.

## Allowed tools

Read campaign artifacts. Use the trusted ASRH workspace CLI when execution or verification is needed.

## Workflow and artifact

Define split, primary endpoint, sample rationale, randomization and decision criteria. Save `protocol.json` as JSON. Include the input artifact hashes and source references.

## Validation and failure

Check every reference against its source and make conclusions only within the documented scope. Return `blocked` for missing inputs and `inconclusive` when the evidence cannot resolve the question. Preserve failures and unfavorable evidence.

## Output schema

Return an object with `status` (pass, fail, blocked or inconclusive), `input_refs` (array of strings), `limitations` (array of strings), and `result` (object with splits, endpoints).

## Example

Pair predictors on the same held-out units.

## Scientific limitation

Pilot sample sizes limit inference.
