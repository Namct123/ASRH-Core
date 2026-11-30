---
name: scientific-falsification
description: Seek evidence against a hypothesis. Use when seek evidence against a hypothesis is required in a scientific campaign.
---

# Seek evidence against a hypothesis

Use when the corresponding ASRH stage requests this work or a reviewer routes a finding to it.

## Inputs

Require falsifiers, model and independent test cases.

## Allowed tools

Read campaign artifacts. Use the trusted ASRH workspace CLI when execution or verification is needed.

## Workflow and artifact

Run prespecified counterexample and boundary checks, retain unfavorable outcomes. Save `falsification.json` as JSON. Include the input artifact hashes and source references.

## Validation and failure

Check every reference against its source and make conclusions only within the documented scope. Return `blocked` for missing inputs and `inconclusive` when the evidence cannot resolve the question. Preserve failures and unfavorable evidence.

## Output schema

Return an object with `status` (pass, fail, blocked or inconclusive), `input_refs` (array of strings), `limitations` (array of strings), and `result` (object with cases, outcomes).

## Example

Test whether numerics change endpoint error beyond tolerance.

## Scientific limitation

Passing cases leaves untested alternatives.
