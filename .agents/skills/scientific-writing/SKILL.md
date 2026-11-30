---
name: scientific-writing
description: Write an evidence-scoped manuscript. Use when write an evidence-scoped manuscript is required in a scientific campaign.
---

# Write an evidence-scoped manuscript

Use when the corresponding ASRH stage requests this work or a reviewer routes a finding to it.

## Inputs

Require verified claims, protocol, analysis and citations.

## Allowed tools

Read campaign artifacts. Use the trusted ASRH workspace CLI when execution or verification is needed.

## Workflow and artifact

Bind numerical statements to analysis, cite primary claims and disclose limitations and AI roles. Save `manuscript-manifest.json` as JSON. Include the input artifact hashes and source references.

## Validation and failure

Check every reference against its source and make conclusions only within the documented scope. Return `blocked` for missing inputs and `inconclusive` when the evidence cannot resolve the question. Preserve failures and unfavorable evidence.

## Output schema

Return an object with `status` (pass, fail, blocked or inconclusive), `input_refs` (array of strings), `limitations` (array of strings), and `result` (object with claim_map, manuscript_hash).

## Example

Report the prespecified result even when negative.

## Scientific limitation

An internal draft requires human authorship and disclosure review.
