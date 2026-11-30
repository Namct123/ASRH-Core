---
name: research-gap-analysis
description: Evaluate a candidate literature gap. Use when evaluate a candidate literature gap is required in a scientific campaign.
---

# Evaluate a candidate literature gap

Use when the corresponding ASRH stage requests this work or a reviewer routes a finding to it.

## Inputs

Require synthesis and proposed comparison.

## Allowed tools

Read-only source search and source retrieval. Read campaign checkpoints.

## Workflow and artifact

Contrast the comparison with the closest prior studies and record any conflicting evidence. Save `gap.json` as JSON. Include the input artifact hashes and source references.

## Validation and failure

Check every reference against its source and make conclusions only within the documented scope. Return `blocked` for missing inputs and `inconclusive` when the evidence cannot resolve the question. Preserve failures and unfavorable evidence.

## Output schema

Return an object with `status` (pass, fail, blocked or inconclusive), `input_refs` (array of strings), `limitations` (array of strings), and `result` (object with comparison, confidence).

## Example

Assess whether prior studies compared the same methods under distribution shift.

## Scientific limitation

Absence in retrieved records does not establish novelty.
