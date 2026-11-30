---
name: mathematical-modeling
description: Formulate a mathematical model. Use when formulate a mathematical model is required in a scientific campaign.
---

# Formulate a mathematical model

Use when the corresponding ASRH stage requests this work or a reviewer routes a finding to it.

## Inputs

Require observable states, parameters and physical assumptions.

## Allowed tools

Read campaign artifacts. Use the trusted ASRH workspace CLI when execution or verification is needed.

## Workflow and artifact

Define domains, units, equations and boundary conditions. State approximations. Save `model.json` as JSON. Include the input artifact hashes and source references.

## Validation and failure

Check every reference against its source and make conclusions only within the documented scope. Return `blocked` for missing inputs and `inconclusive` when the evidence cannot resolve the question. Preserve failures and unfavorable evidence.

## Output schema

Return an object with `status` (pass, fail, blocked or inconclusive), `input_refs` (array of strings), `limitations` (array of strings), and `result` (object with equations, domains).

## Example

Derive a heat balance with explicit inputs and losses.

## Scientific limitation

Derivations apply within their stated assumptions.
