---
name: scientific-figure-generation
description: Visualize validated results. Use when visualize validated results is required in a scientific campaign.
---

# Visualize validated results

Use when the corresponding ASRH stage requests this work or a reviewer routes a finding to it.

## Inputs

Require verified analysis, units and figure scope.

## Allowed tools

Read campaign artifacts. Use the trusted ASRH workspace CLI when execution or verification is needed.

## Workflow and artifact

Generate figures programmatically with traceable inputs, labels and uncertainty when appropriate. Save `figure-manifest.json` as JSON. Include the input artifact hashes and source references.

## Validation and failure

Check every reference against its source and make conclusions only within the documented scope. Return `blocked` for missing inputs and `inconclusive` when the evidence cannot resolve the question. Preserve failures and unfavorable evidence.

## Output schema

Return an object with `status` (pass, fail, blocked or inconclusive), `input_refs` (array of strings), `limitations` (array of strings), and `result` (object with source_hash, figure_hash).

## Example

Plot paired errors from verified analysis.

## Scientific limitation

Visualizations inherit the source study limitations.
