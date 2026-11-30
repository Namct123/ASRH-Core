---
name: uncertainty-quantification
description: Measure uncertainty calibration. Use when measure uncertainty calibration is required in a scientific campaign.
---

# Measure uncertainty calibration

Use when the corresponding ASRH stage requests this work or a reviewer routes a finding to it.

## Inputs

Require validation residuals and frozen evaluation data.

## Allowed tools

Read campaign artifacts. Use the trusted ASRH workspace CLI when execution or verification is needed.

## Workflow and artifact

Fit calibration on validation only and report final subgroup coverage and sample counts. Save `calibration.json` as JSON. Include the input artifact hashes and source references.

## Validation and failure

Check every reference against its source and make conclusions only within the documented scope. Return `blocked` for missing inputs and `inconclusive` when the evidence cannot resolve the question. Preserve failures and unfavorable evidence.

## Output schema

Return an object with `status` (pass, fail, blocked or inconclusive), `input_refs` (array of strings), `limitations` (array of strings), and `result` (object with quantiles, coverage).

## Example

Measure held-out residual-radius coverage.

## Scientific limitation

Coverage can change across distributions.
