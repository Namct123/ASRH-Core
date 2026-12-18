# Documentation design

The landing pages follow a reader from one question to an audited result. Keep the short overview and offline path visible before architecture detail. Put long procedures and run-specific numbers in the [worked example](DEMO.md). Preserve older commands in the [classic guide](CLASSIC.vi.md).

## Identity

The three vertices mark protocol, execution and evidence. The connecting triangle also forms the letter A. The check indicates verification of recorded artifacts. It makes no claim about the validity of a study.

| Asset | Use |
| --- | --- |
| [Logo](assets/asrh-logo.svg) | Centered at 96 px on both landing pages |
| [Icon](assets/asrh-icon.svg) | Simplified mark for small square placements |
| [Banner](assets/asrh-banner.svg) | Documentation hub only |

The core colors are navy `#0F172A`, blue `#2563EB` and cyan `#06B6D4`. The banner adds light text. Keep the mark self-contained, with a viewBox and a title. Check 32, 64, 96 and 128 px against light and dark backgrounds. Do not add external scripts, linked fonts or raster data.

## Diagram sources

The [system](assets/diagrams/system.mmd), [job states](assets/diagrams/jobs.mmd) and [provenance](assets/diagrams/provenance.mmd) files can be opened in a Mermaid editor. When changing a diagram, replace the corresponding Mermaid block in both READMEs with the same source.

## Maintenance checklist

1. Update [English](../README.md) and [Vietnamese](../README.vi.md) together. Keep command blocks and Mermaid source identical. Use short headings and verify localized anchors after edits.
2. Keep the diagrams inline for GitHub rendering. Check the planner handoff, archive behavior, job transitions and event parents against [planning](../asrh/planning/), [queue](../asrh/v2/queue.py) and [store](../asrh/v2/store.py).
3. Read the Python minimum from [packaging](../pyproject.toml), check the [workflow](../.github/workflows/check.yml) and compare `python -m asrh v2 skills list` with the [skill catalog](RESEARCH_SKILLS.md). Update both skill badges if the count changes. The CI badge is live. The remaining badges describe repository properties.
4. Refresh screenshots only from the [synthetic run](DEMO.md). Capture the dashboard, expanded evidence and paired experiment on loopback. Render the actual PDF content for the report. Check all pixels for account details, paths, unapproved results and secrets.
5. Validate relative links with case-sensitive paths. Check the table widths, language switch, image descriptions and Mermaid blocks in both color schemes at desktop and mobile sizes. Confirm the license and citation status again before adding badges.
6. Keep the benchmark commit and scope attached to any measured numbers. Do not turn a local test total into a permanent status badge.
