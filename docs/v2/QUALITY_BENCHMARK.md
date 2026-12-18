# P4.5 · Compare claim reviewers locally

Use this regression suite to find which statements improved or regressed after changing a reviewer. It compares the P4.3 claim checker (`claims`) and P4.4 checker plus NLI panel (`panel`) through adapters in the current checkout. It does not reconstruct historical installations or measure end-to-end literature discovery.

## Run and replay

From the repository root with Python 3.11 or newer, run the dependency-free baseline.

```sh
python -m asrh quality run --project dev-a --engine claims --split development
python -m asrh quality verify --project dev-a
```

For the panel, install the optional NLI dependencies with `python -m pip install ".[nli]"` during setup. Supply two to four trusted local checkpoint directories. Each needs config.json with three labeled classes, tokenizer.json and model_quantized.onnx. Use distinct architectures and weights. Replace the example paths below. No automatic downloads occur during scoring.

```sh
python -m asrh quality run --project dev-b --engine panel --split development --nli models/mobilebert --nli models/deberta
python -m asrh quality compare --baseline dev-a --project dev-b
```

Freeze code and models after development. Repeat both runs using `--split evaluation` with fresh project names and compare those projects. To measure a later version, leave the old run intact and run the changed engine under another project name. Use the same `--workspace PATH` on all commands when moving the ledger. Keep the full project directory, including the object store.

## Reading the results

[Protocol](P4_5_ACCEPTANCE.md) · [Scenario inputs](../../asrh/quality/scenarios.json) · [Scoring](../../asrh/quality/scoring.py)

- Each domain has two development and four evaluation scenarios. Each scenario has 12 related variants. The 72 development and 144 evaluation cases cover engineering, quantitative economics and logistics. Examples include spring force, real growth and reorder points. Documents are short synthetic English texts. Source order varies. Only the statement, citations and documents go into the reviewer. This is an interface boundary within one process.
- Three controls should be kept intact. Five errors require a checked correction matching both sentence and citation. Four ambiguous or incomplete claims should be held unchanged. A failure scores zero. A conservative reviewer can miss valid claims even when it makes no unsafe acceptances.
- Detection requires a conflict, wrong attribution or panel counterevidence on a repairable case. Grounded critique additionally requires the expected evidence type and reference quote or an anchored consensus contradiction on the target page. This proxy measures evidence location, not the quality of a written rationale. A neutral abstention earns no detection credit.
- Exact repair uses all repairable cases as denominator. Repair precision uses accepted repairs. False flags and harmful edits use valid controls. Unsafe counts every accepted wrong answer across all cases. Empty rates are null. Counts are descriptive. Compare groups before drawing conclusions from individual mutations.
- Find per-case outcomes under `.asrh/v2/quality-v1/PROJECT/report.json`. Each case ID names an Evidence Ledger event containing the first review, revision history and raw votes. The inputs and references events map IDs to packets and expected answers. Comparison reports gained and lost IDs, changes in correct counts by group, domain and kind, plus both journal heads. The identical flag compares complete receipt hashes.
- Verification audits the chain, checks the exported report and scores archived receipts without models. Matching reviewer code also reconstructs decisions from votes. If code changed, decision_replay is false for that run. Use its original checkout for full replay. Changes to the scoring code or fixtures require a new baseline. Matching hashes alone cannot authenticate who created a ledger.

The labels are public and programmatic. Arithmetic references are checked with decimal arithmetic. Neither reviewer is given the reference formula. Keep new independent data for confirmation. No score authorizes scientific approval or release.
