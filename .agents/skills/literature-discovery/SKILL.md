---
name: literature-discovery
description: Find relevant primary research. Use when find relevant primary research is required in a scientific campaign.
---

# Find relevant primary research

Use when the corresponding ASRH stage requests this work or a reviewer routes a finding to it.

## Inputs

Require question, inclusion criteria, source list.

## Allowed tools

Read-only source search and source retrieval. Read campaign checkpoints.

## Workflow and artifact

Search bibliographic indexes and publisher sites. Deduplicate by DOI and retain dated queries. Save `search-log.json` as JSON. Include the input artifact hashes and source references.

## Validation and failure

Check every reference against its source and make conclusions only within the documented scope. Return `blocked` for missing inputs and `inconclusive` when the evidence cannot resolve the question. Preserve failures and unfavorable evidence.

## Output schema

Return an object with `status` (pass, fail, blocked or inconclusive), `input_refs` (array of strings), `limitations` (array of strings), and `result` (object with records, queries).

## Example

Log a query on measurement bias and retain screened publisher records.

## Scientific limitation

A bounded search leaves novelty unresolved.
