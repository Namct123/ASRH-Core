---
name: physics-modeling
description: Specify physics and validity constraints. Use when specify physics and validity constraints is required in a scientific campaign.
---

# Specify physics and validity constraints

Use when the corresponding ASRH stage requests this work or a reviewer routes a finding to it.

## Inputs

Require system description, parameter ranges and observables.

## Allowed tools

Read campaign artifacts. Use the trusted ASRH workspace CLI when execution or verification is needed.

## Workflow and artifact

Specify forces or reduced dynamics, limits, reference frame and approximation scope. Save `physics.json` as JSON. Include the input artifact hashes and source references.

## Validation and failure

Check every reference against its source and make conclusions only within the documented scope. Return `blocked` for missing inputs and `inconclusive` when the evidence cannot resolve the question. Preserve failures and unfavorable evidence.

## Output schema

Return an object with `status` (pass, fail, blocked or inconclusive), `input_refs` (array of strings), `limitations` (array of strings), and `result` (object with parameters, constraints).

## Example

Specify a thermal relaxation model and its valid temperature range.

## Scientific limitation

Reduced-order parameters require physical calibration.
