---
name: statistical-analysis
description: Estimate scoped effects and uncertainty. Use when estimate scoped effects and uncertainty is required in a scientific campaign.
---

# Estimate scoped effects and uncertainty

Use when the corresponding ASRH stage requests this work or a reviewer routes a finding to it.

## Inputs

Require frozen analysis plan and raw run artifacts.

## Allowed tools

Read campaign artifacts. Use the trusted ASRH workspace CLI when execution or verification is needed.

## Workflow and artifact

Verify sampling units, compute prespecified effects and reproduce uncertainty estimates. Save `analysis.json` as JSON. Include the input artifact hashes and source references.

## Validation and failure

Check every reference against its source and make conclusions only within the documented scope. Return `blocked` for missing inputs and `inconclusive` when the evidence cannot resolve the question. Preserve failures and unfavorable evidence.

## Output schema

Return an object with `status` (pass, fail, blocked or inconclusive), `input_refs` (array of strings), `limitations` (array of strings), and `result` (object with effect, interval, decision).

## Example

Bootstrap paired error differences by independent unit within each stratum.

## Scientific limitation

Small samples create uncertainty in interval estimates.
