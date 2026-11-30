---
name: hypothesis-ranking
description: Prioritize feasible hypotheses. Use when prioritize feasible hypotheses is required in a scientific campaign.
---

# Prioritize feasible hypotheses

Use when the corresponding ASRH stage requests this work or a reviewer routes a finding to it.

## Inputs

Require candidates, criteria and resources.

## Allowed tools

Read campaign artifacts. Use the trusted ASRH workspace CLI when execution or verification is needed.

## Workflow and artifact

Compare pairs with declared criteria, retain reasons and ties, then rank. Save `ranking.json` as JSON. Include the input artifact hashes and source references.

## Validation and failure

Check every reference against its source and make conclusions only within the documented scope. Return `blocked` for missing inputs and `inconclusive` when the evidence cannot resolve the question. Preserve failures and unfavorable evidence.

## Output schema

Return an object with `status` (pass, fail, blocked or inconclusive), `input_refs` (array of strings), `limitations` (array of strings), and `result` (object with comparisons, ranking).

## Example

Prioritize a virtual metric over absent hardware evidence.

## Scientific limitation

Ranking scores represent research priority.
