---
name: ablation-studies
description: Isolate a planned component effect. Use when isolate a planned component effect is required in a scientific campaign.
---

# Isolate a planned component effect

Use when the corresponding ASRH stage requests this work or a reviewer routes a finding to it.

## Inputs

Require frozen candidate, baseline and ablation plan.

## Allowed tools

Read campaign artifacts. Use the trusted ASRH workspace CLI when execution or verification is needed.

## Workflow and artifact

Change only the target component and retain paired raw outputs and secondary status. Save `ablation.json` as JSON. Include the input artifact hashes and source references.

## Validation and failure

Check every reference against its source and make conclusions only within the documented scope. Return `blocked` for missing inputs and `inconclusive` when the evidence cannot resolve the question. Preserve failures and unfavorable evidence.

## Output schema

Return an object with `status` (pass, fail, blocked or inconclusive), `input_refs` (array of strings), `limitations` (array of strings), and `result` (object with contrasts, confounders).

## Example

Remove one feature group while retaining the training and tuning budgets.

## Scientific limitation

An ablation can interact with shared hyperparameters.
