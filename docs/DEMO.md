# Reproduce the offline demo

[Quick Start](../README.md#quick-start) · [Documentation](README.md)

The examples below were checked on a clean clone of [5e7b3df](https://github.com/Namct123/ASRH-Core/commit/5e7b3dfde5511318ef1598e9f23ad5b793a09d27) with Windows 11 x64, CPython 3.12.0 and SQLite 3.42.0. They use synthetic data only. Run from the repository root with an activated environment. Each creation command needs an unused project ID.

## Oscillator

```bash
python -m asrh v2 doctor
python -m asrh v2 demo --project demo1
python -m asrh v2 evidence verify --project demo1
```

The [oscillator protocol](../examples/v2/oscillator.json) runs three virtual cases. A controlled interruption leaves one recorded failure, then recovery completes the work. The demo packages the project and reruns it in a fresh workspace. Check `matched` in `.asrh/v2/projects-v2/demo1/reproduction.json`. A match checks raw results and the development decision with the same source and environment.

| Damping (N·s/m) | Final displacement magnitude (m) |
| ---: | ---: |
| 0.2 | 0.56913670 |
| 1 | 0.33723460 |
| 2 | 0.15312277 |

The recorded paths are deterministic. They cannot establish physical accuracy or estimate variation between independent experiments.

![Virtual oscillator report with three displacement magnitudes and numerical errors](assets/screenshots/report.png)

The image is the content area of the generated PDF. The project writes a fresh `report-*` directory. The optional PDF step uses cached Tectonic resources, Times New Roman and Courier New. Without Tectonic, the PDF status is `BLOCKED`. If an installed Tectonic cannot build, check `report.log` before rerunning `python -m asrh v2 report build --project demo1`. Other report files can still be inspected.

## Trace a result

PowerShell can pass the head of the verified chain directly to the trace command.

```powershell
$receipt = python -m asrh v2 evidence verify --project demo1 | ConvertFrom-Json
python -m asrh v2 evidence trace --project demo1 --event $receipt.journal_head
```

In Bash, use the same event digest.

```bash
head_digest=$(python -m asrh v2 evidence verify --project demo1 | python -c 'import json,sys; print(json.load(sys.stdin)["journal_head"])')
python -m asrh v2 evidence trace --project demo1 --event "$head_digest"
```

Trace follows parent events. To start at a different event, find its `digest` in `python -m asrh v2 project export --project demo1`. An artifact hash identifies stored bytes, while an event digest identifies a journal entry.

Run `python -m asrh v2 dashboard --project demo1`. Open `http://127.0.0.1:8766` locally and expand the job details below the chart. The dashboard refreshes every ten seconds. `/api/status` serves the same snapshot. Stop with Ctrl+C.

![Expanded dashboard snapshot with the frozen protocol digest, job state and result references](assets/screenshots/evidence.png)

## Paired classification

After reviewing the [worker](../examples/p21/ml.py) and [protocol](../examples/p21/ml.json), run the [classification example](../README.md#examples) and then `python -m asrh v2 dashboard --project trial-ml --port 8767`. Open `http://127.0.0.1:8767` locally.

![Paired classification results showing eight completed jobs, a bootstrap interval and a permutation test](assets/screenshots/experiment.png)

The eight synthetic pairs yielded mean classification error 0.4975 for the majority-class baseline and 0.1900 for nearest centroid. The mean difference was −0.3075, the 95% percentile bootstrap interval was [−0.375, −0.2374375], and the one-sided exact permutation p-value was 0.00390625. These illustrate the analysis contract on generated data. They cannot establish real-world model quality.

## Recovery benchmark

The same [commit and environment](#reproduce-the-offline-demo) were used for the [seed-echo workload](../asrh/v2/stress.py).

```bash
python -m asrh v2 benchmark run --project recovery-demo
python -m asrh v2 evidence verify --project recovery-demo
```

The child process exited after **110** committed results. The reopened queue processed **146** more and finished with **256** results. The benchmark checked the unchanged prefix, job IDs, seeds and raw values. The separate verification returned the same journal head as `benchmark.json` and counted 1,288 artifact references. Counts refer to this run. Heads and elapsed times can vary.

This probe uses direct, deterministic seed echoes and an intentional process exit. It does not measure model throughput, physical power loss or distributed recovery. Run `python -m scripts.verify_v2_local` separately for temporary-workspace probes including duplicate result detection and timeout handling.
