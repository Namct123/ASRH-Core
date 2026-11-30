---
name: automated-peer-review
description: Produce independent criterion-level findings. Use when produce independent criterion-level findings is required in a scientific campaign.
---

# Produce independent criterion-level findings

Use when the corresponding ASRH stage requests this work or a reviewer routes a finding to it.

## Inputs

Require read-only manuscript, rubric and evidence package.

## Allowed tools

Read campaign artifacts. Use the trusted ASRH workspace CLI when execution or verification is needed.

## Workflow and artifact

Assess evidence and limitations per criterion, record uncertainty and preserve disagreements. Save `review.json` as JSON. Include the input artifact hashes and source references.

## Validation and failure

Check every reference against its source and make conclusions only within the documented scope. Return `blocked` for missing inputs and `inconclusive` when the evidence cannot resolve the question. Preserve failures and unfavorable evidence.

## Output schema

Return an object with `status` (pass, fail, blocked or inconclusive), `input_refs` (array of strings), `limitations` (array of strings), and `result` (object with scores, evidence, required_revisions).

## Example

Flag novelty when source coverage is incomplete.

## Scientific limitation

Checklist scores have no calibrated publication probability.
