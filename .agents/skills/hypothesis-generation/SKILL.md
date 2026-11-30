---
name: hypothesis-generation
description: Generate scoped falsifiable research hypotheses. Use when generate scoped falsifiable research hypotheses is required in a scientific campaign.
---

# Generate scoped falsifiable research hypotheses

Use when the corresponding ASRH stage requests this work or a reviewer routes a finding to it.

## Inputs

Require research gap, measurable outcomes and constraints.

## Allowed tools

Read campaign artifacts. Use the trusted ASRH workspace CLI when execution or verification is needed.

## Workflow and artifact

Write rival predictions and a measurable result that would falsify each one. Save `hypotheses.json` as JSON. Include the input artifact hashes and source references.

## Validation and failure

Check every reference against its source and make conclusions only within the documented scope. Return `blocked` for missing inputs and `inconclusive` when the evidence cannot resolve the question. Preserve failures and unfavorable evidence.

## Output schema

Return an object with `status` (pass, fail, blocked or inconclusive), `input_refs` (array of strings), `limitations` (array of strings), and `result` (object with hypotheses, falsifiers).

## Example

Test a prespecified threshold on paired prediction errors.

## Scientific limitation

Hypotheses require empirical or mathematical verification.
