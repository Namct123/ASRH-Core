"""Optional independent exact permutation check on the three synthetic examples."""
import argparse
from contextlib import closing
import json

from asrh.v2.queue import Queue


def check(root, project):
    import numpy as np
    import scipy
    from scipy.stats import permutation_test

    with closing(Queue(root, project)) as q:
        q.verify()
        stats = q.json(q.last("metrics")["payload"]["artifacts"]["metrics"])
        rows = [q.json(j["result"]) for j in q.jobs()]
        a = np.array([r["baseline"] for r in rows if "baseline" in r])
        b = np.array([r["candidate"] for r in rows if "candidate" in r])
        kind = "samples" if stats["plan"]["design"] == "paired" else "independent"
        if stats["method"] != "exact":
            raise ValueError("Use an exact protocol")
        def difference(x, y, axis):
            return np.mean(x,axis=axis)-np.mean(y,axis=axis)
        result = permutation_test((b,a),difference,permutation_type=kind,
                                  n_resamples=np.inf,alternative=stats["plan"]["alternative"])
        if not (np.isclose(result.statistic,stats["effect"],atol=1e-12,rtol=0)
                and np.isclose(result.pvalue,stats["p_value"],atol=1e-12,rtol=0)):
            raise ValueError("Difference from SciPy (check two-sided tail convention)")
        return dict(project=project,scipy=scipy.__version__,effect=float(result.statistic),
                    p_value=float(result.pvalue),decision_event=q.last("decision")["digest"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace",default=".asrh/v2")
    parser.add_argument("--prefix",default="p21")
    args = parser.parse_args()
    print(json.dumps([check(args.workspace,args.prefix+k) for k in ("ml","compression","solar")],indent=2))
