---
name: literature-review
description: Synthesize research across screened sources. Use when synthesize research across screened sources is required in a scientific campaign.
---

# Synthesize research across screened sources

Use when the corresponding ASRH stage requests this work or a reviewer routes a finding to it.

## Inputs

Require screened records and full text.

## Allowed tools

Read-only source search and source retrieval. Read campaign checkpoints.

## Workflow and artifact

Extract methods, populations, findings, and scope. Group findings with supporting source passages. Save `synthesis.json` as JSON. Include the input artifact hashes and source references.

## Validation and failure

Check every reference against its source and make conclusions only within the documented scope. Return `blocked` for missing inputs and `inconclusive` when the evidence cannot resolve the question. Preserve failures and unfavorable evidence.

## Output schema

Return an object with `status` (pass, fail, blocked or inconclusive), `input_refs` (array of strings), `limitations` (array of strings), and `result` (object with themes, exclusions).

## Example

Compare identification and calibration studies.

## Scientific limitation

Methods and outcomes may be incomparable.
