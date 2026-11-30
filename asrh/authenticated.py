"""Subscription-authenticated Codex sessions with schema-bound research outputs."""

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
from datetime import datetime, timezone

_RECOGNIZED_ENV = {
    "path", "systemroot", "windir", "systemdrive", "comspec", "pathext", "temp", "tmp",
    "userprofile", "home", "localappdata", "appdata", "programdata", "programfiles",
    "programfiles(x86)", "programw6432", "homedrive", "homepath", "codex_home",
    "ssl_cert_file", "ssl_cert_dir", "xdg_config_home", "xdg_data_home", "xdg_cache_home",
}
_ALLOWED_ITEMS = {"agent_message", "reasoning", "todo_list"}
_SECRET = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{12,}|gh[pousr]_[A-Za-z0-9]{12,}|"
    r"github_pat_[A-Za-z0-9_]{12,}|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}|"
    r"Bearer\s+[A-Za-z0-9._~-]{12,})\b", re.IGNORECASE)


class CodexRunError(ValueError):
    pass


def json_bytes(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False).encode("utf-8")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def safe(value):
    if isinstance(value, str):
        return _SECRET.sub("[redacted]", value)
    if isinstance(value, list):
        return [safe(item) for item in value]
    if isinstance(value, dict):
        return {safe(key): safe(item) for key, item in value.items()}
    return value


def binary():
    found = os.environ.get("ASRH_CODEX_BIN") or os.environ.get("CODEX_APP_RUNTIME_CLI_PATH") or shutil.which("codex")
    if not found:
        raise CodexRunError("Codex CLI unavailable")
    return found


def child_env():
    return {key: value for key, value in os.environ.items() if key.lower() in _RECOGNIZED_ENV}


def subscription_status():
    command = [binary(), "login", "status"]
    result = subprocess.run(command, env=child_env(), capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=20, check=False)
    status = (result.stdout + result.stderr).lower()
    if result.returncode == 0 and "logged in using chatgpt" in status:
        return "chatgpt"
    if "logged in using an api key" in status:
        return "api_key_disabled"
    if "not logged in" in status:
        return "signed_out"
    return "authentication_unverified"


def classification(value):
    text = value.lower()
    for tag, words in (
        ("sandbox_or_permissions", ("sandbox", "access is denied", "permission denied")),
        ("network", ("connection", "dns", "stream disconnected", "failed to lookup")),
        ("authentication", ("unauthorized", "authentication", "login required", "401")),
        ("rate_limit", ("rate limit", "too many requests", "429", "usage limit")),
        ("model_unavailable", ("unsupported model", "not supported", "model not found")),
    ):
        if any(word in text for word in words):
            return tag
    return "unspecified_cli_error"


def parse_events(output):
    events, summaries, texts, errors = [], [], [], []
    usage, thread_id = None, None
    tool_activity = False
    for line in output.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict):
            continue
        events.append(event)
        kind = event.get("type")
        if not isinstance(kind, str):
            continue
        summary = {"type": safe(kind)}
        if kind == "thread.started":
            candidate = event.get("thread_id", "")
            if isinstance(candidate, str) and re.fullmatch(r"[0-9a-f-]{32,36}", candidate):
                thread_id = candidate
        if kind.startswith("item."):
            item = event.get("item") or {}
            item_kind = item.get("type")
            summary["item_type"] = safe(item_kind)
            if item_kind not in _ALLOWED_ITEMS:
                tool_activity = True
            if item_kind == "agent_message" and kind == "item.completed":
                texts.append(item.get("text", ""))
        if kind == "turn.completed":
            value = event.get("usage") or {}
            fields = ("input_tokens", "cached_input_tokens", "output_tokens")
            observed = {field: value.get(field) for field in fields}
            if all(type(item) is int and item >= 0 for item in observed.values()):
                usage = observed
        if kind in ("error", "turn.failed"):
            errors.append(classification(json.dumps(event)))
        summaries.append(summary)
    if tool_activity:
        failure = "tool_activity_disqualifies_session"
    elif not events or usage is None or not texts:
        failure = errors[-1] if errors else "incomplete_event_stream"
    else:
        failure = None
    return {"events": summaries, "usage": usage, "session_id": thread_id,
            "tool_activity": tool_activity, "diagnostics": errors, "failure": failure}, texts


def run_session(prompt, schema, output, *, timeout=120, model=None):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    clock = time.monotonic()
    record = {"started_utc": datetime.now(timezone.utc).isoformat(),
              "prompt_sha256": sha(prompt.encode()), "schema_sha256": sha(json_bytes(schema)),
              "timeout_s": timeout, "requested_model": model,
              "authentication": None, "status": "failed", "transport": "codex exec JSONL"}
    record["reasoning_effort"] = "low"
    try:
        record["authentication"] = subscription_status()
        if record["authentication"] != "chatgpt":
            record["failure"] = record["authentication"]
            raise CodexRunError(f"ChatGPT subscription authentication unavailable: {record['authentication']}")
        with tempfile.TemporaryDirectory(prefix="asrh-codex-") as directory:
            schema_path = Path(directory) / "response-schema.json"
            schema_path.write_bytes(json_bytes(schema))
            command = [
                binary(), "-a", "never", "exec", "--sandbox", "read-only", "--ephemeral",
                "--ignore-user-config", "--skip-git-repo-check", "--json", "--color", "never",
                "-c", 'model_reasoning_effort="low"',
                "--cd", directory, "--output-schema", str(schema_path),
            ]
            if model:
                command += ["--model", model]
            result = subprocess.run(command + ["-"], cwd=directory, env=child_env(), input=prompt,
                                    capture_output=True, text=True, encoding="utf-8",
                                    errors="replace", timeout=timeout, check=False)
        record["exit_code"] = result.returncode
        record["event_stream_sha256"] = sha(result.stdout.encode())
        summary, answers = parse_events(result.stdout)
        record.update(summary)
        if result.returncode != 0 or record["failure"]:
            record["failure"] = (record["failure"] if record["failure"] not in
                                 (None, "incomplete_event_stream") else classification(result.stderr))
            raise CodexRunError(f"Codex session failed: {record['failure']}")
        response = safe(json.loads(answers[-1]))
        if not isinstance(response, dict):
            raise CodexRunError("Schema output must be a JSON object")
        record["output_sha256"] = sha(json_bytes(response))
        (output / "response.json").write_bytes(json_bytes(response) + b"\n")
        record["status"] = "completed"
        return response, record
    except subprocess.TimeoutExpired as exc:
        record["failure"] = "timeout"
        raise CodexRunError("Codex session time limit reached") from exc
    except json.JSONDecodeError as exc:
        record["failure"] = "invalid_schema_response"
        raise CodexRunError("Codex response did not parse as JSON") from exc
    finally:
        record["elapsed_s"] = time.monotonic() - clock
        (output / "execution.json").write_bytes(json_bytes(record) + b"\n")


def object_schema(properties):
    return {"type": "object", "properties": properties, "required": list(properties),
            "additionalProperties": False}


STRING = {"type": "string"}
STRINGS = {"type": "array", "items": STRING}
RESEARCH_SCHEMA = object_schema({
    "proposed_hypotheses": {"type": "array", "items": object_schema({
        "mechanism": STRING, "evidence_ids": STRINGS, "discriminating_experiment": STRING,
        "falsifier": STRING,
    })},
    "limitations": STRINGS,
    "claim_to_avoid": STRING,
})
