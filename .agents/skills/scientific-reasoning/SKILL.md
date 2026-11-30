---
name: scientific-reasoning
description: Trace scientific arguments to evidence. Use when trace scientific arguments to evidence is required in a scientific campaign.
---

# Trace scientific arguments to evidence

Use when the corresponding ASRH stage requests this work or a reviewer routes a finding to it.

## Inputs

Require question, assumptions and evidence links.

## Allowed tools

Read campaign artifacts. Use the trusted ASRH workspace CLI when execution or verification is needed.

## Workflow and artifact

Separate premises, inference and alternatives. Track unresolved assumptions. Save `argument.json` as JSON. Include the input artifact hashes and source references.

## Validation and failure

Check every reference against its source and make conclusions only within the documented scope. Return `blocked` for missing inputs and `inconclusive` when the evidence cannot resolve the question. Preserve failures and unfavorable evidence.

## Output schema

Return an object with `status` (pass, fail, blocked or inconclusive), `input_refs` (array of strings), `limitations` (array of strings), and `result` (object with premises, conclusions).

## Example

Link the proposed mechanism to an equation and testable prediction.

## Scientific limitation

The argument inherits evidence scope and uncertainty.
