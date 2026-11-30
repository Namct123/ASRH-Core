---
name: citation-verification
description: Verify bibliographic metadata and sentence support. Use when verify bibliographic metadata and sentence support is required in a scientific campaign.
---

# Verify bibliographic metadata and sentence support

Use when the corresponding ASRH stage requests this work or a reviewer routes a finding to it.

## Inputs

Require DOI, title, version, cited sentence.

## Allowed tools

Read-only source search and source retrieval. Read campaign checkpoints.

## Workflow and artifact

Resolve the DOI, compare publisher metadata, and inspect the cited source passage. Save `citation-audit.json` as JSON. Include the input artifact hashes and source references.

## Validation and failure

Check every reference against its source and make conclusions only within the documented scope. Return `blocked` for missing inputs and `inconclusive` when the evidence cannot resolve the question. Preserve failures and unfavorable evidence.

## Output schema

Return an object with `status` (pass, fail, blocked or inconclusive), `input_refs` (array of strings), `limitations` (array of strings), and `result` (object with verified, passages).

## Example

Check both the DOI and whether the source supports a specific claim.

## Scientific limitation

Metadata verification alone cannot establish claim support.
