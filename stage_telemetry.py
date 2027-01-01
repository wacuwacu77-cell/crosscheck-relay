"""Extract observables from approved provider CLI event streams."""

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID


TOKEN_FIELDS = {
    "codex": {
        "input_tokens": "input_tokens", "output_tokens": "output_tokens",
        "cache_read_tokens": "cached_input_tokens",
        "reasoning_tokens": "reasoning_output_tokens",
    },
    "claude": {
        "input_tokens": "input_tokens", "output_tokens": "output_tokens",
        "cache_read_tokens": "cache_read_input_tokens",
        "cache_write_tokens": "cache_creation_input_tokens",
    },
    "copilot": {
        "input_tokens": "inputTokens", "output_tokens": "outputTokens",
        "cache_read_tokens": "cacheReadTokens", "cache_write_tokens": "cacheWriteTokens",
        "reasoning_tokens": "reasoningTokens",
    },
}


def event_rows(lines):
    for line in lines:
        if not line.strip():
            continue
        row = json.loads(line)
        if not isinstance(row, dict):
            raise ValueError("Expected a native JSON event object")
        yield row


def structured_answer(provider, stdout):
    completed = False
    answer = None
    end = "turn.completed" if provider == "codex" else "assistant.turn_end"
    failure = "turn.failed" if provider == "codex" else "session.error"
    for row in event_rows(stdout.splitlines()):
        kind = row.get("type")
        if provider == "copilot" and row.get("agentId"):
            continue
        if provider == "copilot" and kind == "assistant.turn_start":
            completed = False
            answer = None
        if kind == failure:
            raise ValueError("Structured execution failed")
        if kind == end:
            if completed:
                raise ValueError("Ambiguous structured completion")
            completed = True
        if provider == "codex" and kind == "item.completed":
            item = row.get("item") or {}
            if item.get("type") != "agent_message" or item.get("phase") == "commentary":
                continue
            text = item.get("text")
        elif provider == "copilot" and kind == "assistant.message":
            item = row.get("data") or {}
            if item.get("toolRequests") or item.get("phase") == "commentary":
                answer = None
                continue
            text = item.get("content")
        else:
            continue
        if completed:
            raise ValueError("Answer arrived after completion")
        if isinstance(text, str) and text.strip():
            answer = text
    if not completed or answer is None:
        raise ValueError("Structured execution has no completed answer")
    return answer


def identifier(value):
    return value if isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9._:/-]{1,150}", value) else None


def unanimous(values):
    values = set(map(identifier, values))
    return next(iter(values)) if len(values) == 1 else None


def totals(provider, rows):
    usage = {}
    for key, source in TOKEN_FIELDS[provider].items():
        values = [row.get(source) for row in rows]
        usage[key] = (sum(values) if values and all(type(n) is int and n >= 0 for n in values)
                      else None)
    return usage


def codex_context(thread_id, started, ended):
    if not isinstance(thread_id, str) or str(UUID(thread_id)) != thread_id:
        return None, None
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    days = {datetime.fromtimestamp(t, z).strftime("%Y/%m/%d")
            for t in (started, ended) for z in (None, timezone.utc)}
    files = [f for day in days for f in (home / "sessions" / day).glob(f"rollout-*-{thread_id}.jsonl")]
    if len(files) != 1:
        return None, None
    with files[0].open(encoding="utf-8") as stream:
        rows = event_rows(stream)
        header = next(rows, {})
        if header.get("type") != "session_meta":
            return None, None
        meta = header["payload"]
        opened = datetime.fromisoformat(meta["timestamp"]).timestamp()
        if meta.get("id") != thread_id or not started <= opened <= ended:
            return None, None
        contexts = [row["payload"] for row in rows if row.get("type") == "turn_context"]
    turn_ids = {row.get("turn_id") for row in contexts}
    if len(turn_ids) != 1 or not next(iter(turn_ids)):
        return None, None
    return unanimous(row.get("model") for row in contexts), unanimous(row.get("effort") for row in contexts)


def observed_telemetry(provider, stdout, started, ended):
    try:
        rows = list(event_rows(stdout.splitlines()))
        if provider == "codex":
            starts = [r for r in rows if r.get("type") == "thread.started"]
            complete = [r for r in rows if r.get("type") == "turn.completed"]
            if len(starts) != 1 or len(complete) != 1:
                return {}
            model, effort = None, None
            try:
                model, effort = codex_context(starts[0].get("thread_id"), started, ended)
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                pass
            usage = [complete[0]["usage"]]
            source = "codex_turn_completed"
            settings_source = "codex_turn_context" if model is not None or effort is not None else None
        elif provider == "copilot":
            calls = {}
            for row in rows:
                if row.get("type") != "assistant.usage":
                    continue
                key, payload = row["id"], row["data"]
                if not isinstance(key, str) or not key or not isinstance(payload, dict):
                    return {}
                if key in calls and calls[key] != payload:
                    return {}
                calls[key] = payload
            if not calls:
                return {}
            usage = list(calls.values())
            model = unanimous(row.get("model") for row in usage)
            effort = unanimous(row.get("reasoningEffort") for row in usage)
            source = settings_source = "copilot_assistant_usage"
        else:
            results = [r for r in rows if r.get("type") == "result"]
            if len(results) != 1:
                return {}
            result = results[0]
            usage = [result["usage"]]
            model_usage = result.get("modelUsage") or {}
            model = identifier(next(iter(model_usage))) if isinstance(model_usage, dict) and len(model_usage) == 1 else None
            effort = None
            source = "claude_result"
            settings_source = "claude_result_model_usage" if model is not None else None
        return {
            "actual_model": model, "actual_reasoning_effort": effort,
            "tokens": totals(provider, usage), "usage_source": source,
            "settings_source": settings_source,
        }
    except (ValueError, KeyError, TypeError, AttributeError):
        return {}
