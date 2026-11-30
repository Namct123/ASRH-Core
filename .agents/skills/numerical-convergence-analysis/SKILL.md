---
name: numerical-convergence-analysis
description: Measure integration sensitivity. Use when measure integration sensitivity is required in a scientific campaign.
---

# Measure integration sensitivity

Use when the corresponding ASRH stage requests this work or a reviewer routes a finding to it.

## Inputs

Require fixed scenarios, solver and tolerance.

## Allowed tools

Read campaign artifacts. Use the trusted ASRH workspace CLI when execution or verification is needed.

## Workflow and artifact

Refine only the numerical resolution and summarize numerical error across trajectories. Save `convergence.json` as JSON. Include the input artifact hashes and source references.

## Validation and failure

Check every reference against its source and make conclusions only within the documented scope. Return `blocked` for missing inputs and `inconclusive` when the evidence cannot resolve the question. Preserve failures and unfavorable evidence.

## Output schema

Return an object with `status` (pass, fail, blocked or inconclusive), `input_refs` (array of strings), `limitations` (array of strings), and `result` (object with resolutions, errors).

## Example

Compare endpoints with eight and sixteen substeps.

## Scientific limitation

Two resolutions quantify sensitivity only.
