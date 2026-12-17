"""Loopback-only transport for already-installed Ollama models."""

from contextlib import closing
from http.client import HTTPConnection
import json
import re

from .ledger import IntegrityError, encode


HOST, PORT = "127.0.0.1", 11434


def _json(path, body=None, *, timeout=5):
    with closing(HTTPConnection(HOST, PORT, timeout=timeout)) as connection:
        if body is None:
            connection.request("GET", path)
        else:
            connection.request("POST", path, encode(body), {"Content-Type": "application/json"})
        response = connection.getresponse()
        if response.status != 200:
            raise IntegrityError(f"Local Ollama {path} returned HTTP {response.status}")
        raw = response.read(1_000_001)
    if len(raw) > 1_000_000:
        raise IntegrityError("Local model response exceeds the size limit")
    result = json.loads(raw)
    if not isinstance(result, dict):
        raise IntegrityError("Invalid local Ollama response")
    return result


def _canonical(model):
    if not isinstance(model, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,119}", model):
        raise IntegrityError("Provide an installed Ollama model name")
    if re.search(r"(?:^|[-:/])cloud(?:$|[-:/])", model, re.I):
        raise IntegrityError("Cloud model names are unavailable in the local backend")
    return model if ":" in model.rsplit("/", 1)[-1] else model + ":latest"


def _installed(model):
    for entry in _json("/api/tags")["models"]:
        name = entry.get("model") or entry.get("name")
        if name not in (model, model.removesuffix(":latest")):
            continue
        if (entry.get("remote_host") or entry.get("remote_model") or
            not isinstance(entry.get("size"), int) or entry["size"] <= 0 or
            not re.fullmatch(r"[0-9a-f]{64}", entry.get("digest") or "")):
            break
        return entry["digest"]
    raise IntegrityError(f"Ollama model {model} is not installed as a local model")


def respond(packet, model, receipt, *, schema, options=None):
    model = _canonical(model)
    model_digest = _installed(model)
    options = options or {"num_ctx": 16384, "num_predict": 3200, "temperature": 0, "seed": 21}
    receipt.update(resolved_model=model, model_digest=model_digest, options=options, response_schema=schema)
    context = (json.dumps(packet["context"], ensure_ascii=False, sort_keys=True)
               if packet.get("unicode") else encode(packet["context"]).decode())
    response = _json("/api/chat", {
        "model": model, "format": schema, "stream": False, "options": options,
        "messages": [
            {"role": "system", "content": packet["instructions"]},
            {"role": "user", "content": context},
        ],
    }, timeout=240)
    receipt.update(done_reason=response.get("done_reason"), eval_count=response.get("eval_count"),
                   prompt_eval_count=response.get("prompt_eval_count"))
    if isinstance(response.get("message"), dict):
        receipt["raw_output"] = response["message"].get("content")
    if (response.get("done") is not True or response.get("done_reason") != "stop" or
        response.get("remote_host") or response.get("remote_model") or _canonical(response.get("model")) != model):
        raise IntegrityError("Ollama did not complete the request with the selected local model")
    if _installed(model) != model_digest:
        raise IntegrityError("The local model tag changed during the request")
    return json.loads(receipt["raw_output"])
