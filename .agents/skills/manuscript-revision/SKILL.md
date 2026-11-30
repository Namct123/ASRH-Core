---
name: manuscript-revision
description: Resolve findings with tracked evidence. Use when resolve findings with tracked evidence is required in a scientific campaign.
---

# Resolve findings with tracked evidence

Use when the corresponding ASRH stage requests this work or a reviewer routes a finding to it.

## Inputs

Require revision history, review findings and frozen study.

## Allowed tools

Read campaign artifacts. Use the trusted ASRH workspace CLI when execution or verification is needed.

## Workflow and artifact

Route scientific issues to verification or a new protocol. Record textual edits and rerun affected checks. Save `revision.json` as JSON. Include the input artifact hashes and source references.

## Validation and failure

Check every reference against its source and make conclusions only within the documented scope. Return `blocked` for missing inputs and `inconclusive` when the evidence cannot resolve the question. Preserve failures and unfavorable evidence.

## Output schema

Return an object with `status` (pass, fail, blocked or inconclusive), `input_refs` (array of strings), `limitations` (array of strings), and `result` (object with responses, versions, open_findings).

## Example

Revise overbroad scope language and retain open physics concerns.

## Scientific limitation

Text changes cannot repair missing evidence.
