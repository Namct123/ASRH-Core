---
name: research-integrity-auditing
description: Verify provenance and evidence alignment. Use when verify provenance and evidence alignment is required in a scientific campaign.
---

# Verify provenance and evidence alignment

Use when the corresponding ASRH stage requests this work or a reviewer routes a finding to it.

## Inputs

Require journal, artifacts, protocol and claims.

## Allowed tools

Read campaign artifacts. Use the trusted ASRH workspace CLI when execution or verification is needed.

## Workflow and artifact

Check hashes, timestamps, failed runs, split boundaries and the underlying claim calculation. Save `integrity.json` as JSON. Include the input artifact hashes and source references.

## Validation and failure

Check every reference against its source and make conclusions only within the documented scope. Return `blocked` for missing inputs and `inconclusive` when the evidence cannot resolve the question. Preserve failures and unfavorable evidence.

## Output schema

Return an object with `status` (pass, fail, blocked or inconclusive), `input_refs` (array of strings), `limitations` (array of strings), and `result` (object with findings, affected_claims).

## Example

Reject a reported effect that differs from raw outputs.

## Scientific limitation

A local ledger depends on trusted host access.
