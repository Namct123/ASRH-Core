---
name: mathematical-verification
description: Check a derivation or theorem. Use when check a derivation or theorem is required in a scientific campaign.
---

# Check a derivation or theorem

Use when the corresponding ASRH stage requests this work or a reviewer routes a finding to it.

## Inputs

Require model equations, theorem and assumptions.

## Allowed tools

Read campaign artifacts. Use the trusted ASRH workspace CLI when execution or verification is needed.

## Workflow and artifact

Test equivalence, limiting cases and counterexamples. Save reproducible checks. Save `math-audit.json` as JSON. Include the input artifact hashes and source references.

## Validation and failure

Check every reference against its source and make conclusions only within the documented scope. Return `blocked` for missing inputs and `inconclusive` when the evidence cannot resolve the question. Preserve failures and unfavorable evidence.

## Output schema

Return an object with `status` (pass, fail, blocked or inconclusive), `input_refs` (array of strings), `limitations` (array of strings), and `result` (object with checks, counterexamples).

## Example

Verify the zero-input limit of a first-order response.

## Scientific limitation

Numerical checks do not establish a general proof.
