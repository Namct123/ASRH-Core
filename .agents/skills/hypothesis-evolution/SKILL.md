---
name: hypothesis-evolution
description: Refine hypotheses before protocol freeze. Use when refine hypotheses before protocol freeze is required in a scientific campaign.
---

# Refine hypotheses before protocol freeze

Use when the corresponding ASRH stage requests this work or a reviewer routes a finding to it.

## Inputs

Require hypothesis versions and critiques.

## Allowed tools

Read campaign artifacts. Use the trusted ASRH workspace CLI when execution or verification is needed.

## Workflow and artifact

Preserve lineage and refine the population, metric and falsifier. Save `evolution.json` as JSON. Include the input artifact hashes and source references.

## Validation and failure

Check every reference against its source and make conclusions only within the documented scope. Return `blocked` for missing inputs and `inconclusive` when the evidence cannot resolve the question. Preserve failures and unfavorable evidence.

## Output schema

Return an object with `status` (pass, fail, blocked or inconclusive), `input_refs` (array of strings), `limitations` (array of strings), and `result` (object with parent_ids, changes).

## Example

Scope an effect hypothesis to prespecified strata.

## Scientific limitation

Confirmatory outcomes cannot drive an in-place change.
