"""Local sentence-pair classifiers. No model hub, remote code or implicit downloads."""
import math
import re

from ..ledger import digest
from ..v2.experiment import require, strict_json

LABELS = {"entailment", "contradiction", "neutral"}


class Classifier:
    def __init__(self, folder):
        try:
            import onnxruntime as ort
            import tokenizers
        except ImportError as exc:
            raise ValueError("Install the nli extra first") from exc
        files = {k: (folder / k).read_bytes() for k in (
            "config.json", "tokenizer.json", "model_quantized.onnx")}
        config = strict_json(files["config.json"])
        labels = [config["id2label"][str(i)].lower() for i in range(3)]
        family = config.get("model_type")
        require(set(labels) == LABELS and isinstance(family, str)
                and re.fullmatch("[a-z0-9_-]+", family), "Expected labeled 3-way NLI checkpoint")
        self.info = dict(family=family, labels=labels, weights=digest(files["model_quantized.onnx"]),
                         tokenizer=digest(files["tokenizer.json"]), config=digest(files["config.json"]),
                         runtime=ort.__version__, tokenizers=tokenizers.__version__)
        self.tokenizer = tokenizers.Tokenizer.from_str(files["tokenizer.json"].decode())
        self.tokenizer.no_padding()
        self.tokenizer.no_truncation()
        self.limit = min(512, config["max_position_embeddings"])
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        opts.inter_op_num_threads = 1
        try:
            self.session = ort.InferenceSession(files["model_quantized.onnx"], sess_options=opts,
                                                providers=["CPUExecutionProvider"])
        except Exception as exc:
            raise ValueError("Could not open the local ONNX checkpoint") from exc

    def predict(self, premise, hypothesis):
        import numpy as np
        pair = self.tokenizer.encode(premise, hypothesis)
        require(len(pair.ids) <= self.limit, "Pair exceeds model context")
        arrays = dict(input_ids=pair.ids, attention_mask=pair.attention_mask, token_type_ids=pair.type_ids)
        inputs = {i.name: np.asarray([arrays[i.name]], dtype=np.int64) for i in self.session.get_inputs()}
        logits = self.session.run(None, inputs)[0][0].tolist()
        require(len(logits) == 3 and all(math.isfinite(v) for v in logits), "Invalid logits")
        weights = [math.exp(v - max(logits)) for v in logits]
        return dict(zip(self.info["labels"], [round(v / sum(weights), 7) for v in weights]))


def validate_panel(models):
    require(2 <= len(models) <= 4 and all(len({m[key] for m in models}) == len(models)
            for key in ("weights", "family")), "Use 2–4 distinct weight hashes and architectures")


def predict_all(models, premise, claim):
    votes = []
    for model in models:
        try:
            vote = dict(scores=model.predict(premise, claim))
        except Exception as error:
            vote = dict(error=type(error).__name__)
        votes.append(dict(weights=model.info["weights"], **vote))
    return votes


def consensus(models, votes):
    require(len(votes) == len(models), "Missing vote")
    labels = set()
    weak = failed = False
    for model, vote in zip(models, votes):
        require(vote["weights"] == model["weights"], "Model binding mismatch")
        if "error" in vote:
            failed = True
            continue
        scores = vote["scores"]
        require(set(scores) == LABELS and all(type(v) in (float, int) and 0 <= v <= 1 for v in scores.values())
                and abs(sum(scores.values())-1) < 1e-5, "Malformed NLI scores")
        labels.add(max(scores, key=scores.get))
        weak |= max(scores.values()) < 0.8
    if failed:
        return "failed"
    if len(labels) != 1:
        return "disagree"
    return "uncertain" if weak else labels.pop()
