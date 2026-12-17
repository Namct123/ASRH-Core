"""Render only verified numerical results. Do not interpolate arbitrary TeX."""
import csv
import shutil
import subprocess

from ..ledger import encode
from .store import uid
from .view import snapshot


def build(q, pdf=True):
    s = snapshot(q)
    if not s["metrics"] or s["stage"] != "DEVELOPMENT_REVIEW":
        raise ValueError("No reviewed numerical inputs")
    if q.events("replay") and q.last("replay")["name"] != "MATCH":
        raise ValueError("Replay failed")
    q.frozen()
    out = q.root / ("report-" + uid())
    out.mkdir()
    label = ("SYNTHETIC DEMONSTRATION / NOT SCIENTIFIC EVIDENCE" if s["synthetic"]
             else "LOCAL DEVELOPMENT / EXPLORATORY")
    if isinstance(s["metrics"],dict):
        tex = statistics_report(out,s,label)
    else:
        tex = oscillator_report(out,s,label)
    return finish(q,out,tex,pdf)


def statistics_report(out,s,label):
    m = s["metrics"]
    (out/"report.json").write_bytes(encode(s))
    with (out/"metrics.csv").open("w",newline="") as f:
        writer = csv.writer(f)
        keys = ["metric","unit","effect","p_value","decision"]
        writer.writerow(keys+["ci_low","ci_high"])
        writer.writerow([m[k] for k in keys]+m["ci"])
    units = (f'{m["baseline"]["n"]} independent pairs.' if m["plan"]["design"] == "paired"
             else f'Independent groups of {m["baseline"]["n"]} and {m["candidate"]["n"]} units.')
    lines = [label, units,
             f'Baseline mean {m["baseline"]["mean"]:.8g}. Candidate mean {m["candidate"]["mean"]:.8g}.',
             f'Mean difference (candidate minus baseline): {m["effect"]:.8g} {m["unit"]}',
             f'Bootstrap interval ({m["plan"]["confidence"]:.2%}): [{m["ci"][0]:.8g}, {m["ci"][1]:.8g}]',
             f'Permutation test: {m["method"]}, {m["plan"]["alternative"]}, p = {m["p_value"]:.8g}',
             f'Alpha = {m["plan"]["alpha"]:.6g}. Decision: {m["decision"]}.',
             'Review exchangeability and independence before interpretation.']
    (out/"report.md").write_text("\n\n".join(lines),encoding="utf8")
    body = "\\par\n".join(lines).replace("_",r"\_").replace("%",r"\%")
    return (r"""\documentclass{article}
\usepackage{fontspec}
\setmainfont{Times New Roman}
\begin{document}
\section*{""" + m["metric"].replace("_",r"\_") + " / " + m["plan"]["design"] +
            "}\n" + body + "\n" + r"\end{document}")


def oscillator_report(out,s,label):
    rows = [(m["c"], m["terminal_m"], m["max_error_m"]) for m in s["metrics"]]
    (out/"report.json").write_bytes(encode(s))
    (out/"metrics.csv").write_text("c_Ns_per_m,terminal_m,max_error_m\n"+"".join(
        f"{c},{x},{e}\n" for c,x,e in rows))
    (out/"report.md").write_text(f'# {label}\n\n{s["question"]}\n\n{s["decision"]}\n\nSee metrics.csv. Virtual only.',encoding="utf-8")
    bars = "".join(f'<text x="8" y="{i*32+26}">{c:g}</text><rect x="70" y="{i*32+8}" width="{400*x}" height="22" fill="#176955"/><text x="{80+400*x}" y="{i*32+26}">{x:.6f} m</text>' for i,(c,x,e) in enumerate(rows))
    (out/"terminal.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="620" height="{32*len(rows)+40}"><title>Virtual terminal magnitude (m), damping (N s/m)</title>{bars}<text x="8" y="{32*len(rows)+26}">Synthetic | damping (N s/m) vs terminal magnitude (m)</text></svg>')
    table = "\n".join(f"{c:g} & {x:.8f} & {e:.5g} "+r"\\" for c,x,e in rows)
    tex = r"""\documentclass{article}
\usepackage{fontspec}
\setmainfont{Times New Roman}
\setmonofont{Courier New}
\begin{document}
\noindent\small SYNTHETIC DEMONSTRATION\\NOT SCIENTIFIC EVIDENCE
\section*{Virtual oscillator}
Unit mass, k = 4 N/m. Compare final displacement magnitude
against the registered baseline. RK4 versus the analytical solution.
Deterministic trajectories, no independent replication or confidence interval.
\begin{center}\begin{tabular}{rrr}
c (N s/m)& Final magnitude (m)& Max error (m)\\ \hline
""" + table + r"""
\end{tabular}\end{center}
Development decision: """ + s["decision"].replace("_",r"\_") + r""".
Human review required. No physical inference.\\
Ledger head: \texttt{""" + s["integrity"]["journal_head"][:24] + r"""}.
\end{document}"""
    return tex


def finish(q,out,tex,pdf):
    (out/"report.tex").write_text(tex)
    status = "NOT_RUN"
    if pdf and shutil.which("tectonic"):
        proc = subprocess.run(["tectonic","-C","--untrusted","--keep-logs","report.tex"],cwd=out,
                              timeout=60,capture_output=True)
        status = "BUILT" if not proc.returncode and (out/"report.pdf").exists() else "FAILED"
    elif pdf:
        status = "BLOCKED"
    with q.transaction():
        q.verify()
        q.record("report", status, {f.name:q.put(f.read_bytes()) for f in out.iterdir() if f.suffix != ".log"},
                 [q.last("decision")["digest"]], figure=None if not (out/"terminal.svg").exists() else dict(units="m", script="report.py",
                    source=q.last("metrics")["payload"]["artifacts"]["metrics"]))
    return dict(directory=str(out), pdf=status)
