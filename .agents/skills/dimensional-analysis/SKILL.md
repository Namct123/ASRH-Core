---
name: dimensional-analysis
description: Check quantity dimensions. Use when check quantity dimensions is required in a scientific campaign.
---

# Check quantity dimensions

Use when the corresponding ASRH stage requests this work or a reviewer routes a finding to it.

## Inputs

Require equations, units and constants.

## Allowed tools

Read campaign artifacts. Use the trusted ASRH workspace CLI when execution or verification is needed.

## Workflow and artifact

Assign base dimensions and compare both sides of each equation and all additive terms. Save `units-audit.json` as JSON. Include the input artifact hashes and source references.

## Validation and failure

Check every reference against its source and make conclusions only within the documented scope. Return `blocked` for missing inputs and `inconclusive` when the evidence cannot resolve the question. Preserve failures and unfavorable evidence.

## Output schema

Return an object with `status` (pass, fail, blocked or inconclusive), `input_refs` (array of strings), `limitations` (array of strings), and `result` (object with dimensions, mismatches).

## Example

Check that distance divided by speed has units of time.

## Scientific limitation

Dimensional agreement is a necessary condition.
