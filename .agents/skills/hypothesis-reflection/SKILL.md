---
name: hypothesis-reflection
description: Critique candidate hypotheses. Use when critique candidate hypotheses is required in a scientific campaign.
---

# Critique candidate hypotheses

Use when the corresponding ASRH stage requests this work or a reviewer routes a finding to it.

## Inputs

Require hypotheses, assumptions, scenarios.

## Allowed tools

Read campaign artifacts. Use the trusted ASRH workspace CLI when execution or verification is needed.

## Workflow and artifact

Identify confounding, circular explanations and plausible counterexamples. Save `reflection.json` as JSON. Include the input artifact hashes and source references.

## Validation and failure

Check every reference against its source and make conclusions only within the documented scope. Return `blocked` for missing inputs and `inconclusive` when the evidence cannot resolve the question. Preserve failures and unfavorable evidence.

## Output schema

Return an object with `status` (pass, fail, blocked or inconclusive), `input_refs` (array of strings), `limitations` (array of strings), and `result` (object with critiques, counterexamples).

## Example

Consider whether simulator structure favors a baseline.

## Scientific limitation

A critique may identify uncertainty without resolving it.
