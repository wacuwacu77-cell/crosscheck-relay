"""Run one approved advisory stage using recent, trusted provider status records."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter, sleep, time
from uuid import uuid4
from dataclasses import asdict, replace

from handoff_runner import Checkpoint, ProviderStatus, QuotaFailure, ResultSavedError, Stage, run_next
from quota_status import claude_status, codex_status, read_provider
from stage_telemetry import observed_telemetry, structured_answer


def write_json(path, value):
    # Replace a complete record so a terminated process cannot leave half a JSON file.
    from tempfile import NamedTemporaryFile
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                            delete=False) as stream:
        json.dump(value, stream, ensure_ascii=False)
        name = stream.name
    temp = Path(name)
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def provider_status(record, now):
    observed = record.get("observed_at")
    if type(observed) is not int or not 0 <= now - observed <= 300:
        return ProviderStatus("unknown")
    if record.get("state") == "exhausted":
        reset = record.get("recovery_at")
        return ProviderStatus("exhausted", reset if type(reset) is int else None, observed)
    return ProviderStatus("available" if record.get("state") == "available" else "unknown",
                          observed_at=observed)


def preferred_status(host, cached, now):
    """Prefer fresh host evidence on ties and never revive an older observation."""
    def rank(record):
        timestamp = record.get("observed_at")
        return timestamp if type(timestamp) is int and timestamp <= now else -1

    if host and rank(host) == -1:
        return ProviderStatus("unknown")
    if cached and rank(cached) == -1:
        return ProviderStatus("unknown")
    if rank(host) == rank(cached) and host and cached:
        a, b = provider_status(host, now), provider_status(cached, now)
        if "exhausted" in (a.state, b.state):
            denied = [item for item in (a, b) if item.state == "exhausted"]
            resets = [item.recovery_at for item in denied]
            return ProviderStatus("exhausted", max(resets) if all(resets) else None,
                                  denied[0].observed_at)
        if "unknown" in (a.state, b.state):
            return ProviderStatus("unknown")
    return provider_status(host if rank(host) >= rank(cached) else cached, now)


def owner_finished(pid):
    """Require evidence that the recorded writer no longer runs."""
    if type(pid) is not int or not 0 < pid < 2**32 or pid == os.getpid():
        return False
    if os.name != "nt":
        return False  # The installed advisory launcher uses Windows executables.
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
    if not handle:
        return ctypes.get_last_error() == 87  # No process with this ID.
    try:
        return kernel.WaitForSingleObject(handle, 0) == 0
    finally:
        kernel.CloseHandle(handle)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("approval", type=Path, help="Trusted local approval record")
    parser.add_argument("status", type=Path, help="Trusted provider status records")
    parser.add_argument("state_directory", type=Path, help="Dedicated local state directory")
    parser.add_argument("--wait", action="store_true", help="Stay running for official quota recovery")
    args = parser.parse_args()
    root = args.state_directory.resolve(strict=True)
    raw = args.approval.read_bytes()
    approval = json.loads(raw)
    fingerprint = hashlib.sha256(raw).hexdigest()
    if approval.get("approved") is not True or int(time()) >= approval["expires_at"]:
        parser.error("Approval missing or expired")
    if not approval.get("task_id") or not approval.get("candidate"):
        parser.error("Require task and candidate identity")
    # Config must be authored by the trusted host. Never use model-generated commands.
    stages = tuple(Stage(item["role"], tuple(item["providers"])) for item in approval["stages"])
    for item in approval["stages"]:
        telemetry_providers = item.get("telemetry_providers", [])
        if (not isinstance(telemetry_providers, list)
                or any(p not in item["providers"] for p in telemetry_providers)):
            parser.error("Telemetry providers must be approved stage providers")
        if set(item["commands"]) != set(item["providers"]):
            parser.error("Approved commands must match providers")
        for argv in item["commands"].values():
            if (not isinstance(argv, list) or not argv or
                    any(not isinstance(x, str) for x in argv) or
                    not Path(argv[0]).is_absolute() or Path(argv[0]).suffix.lower() != ".exe"):
                parser.error("Use explicit absolute executable paths and argument lists")

    state_file = root / "checkpoint.json"
    checkpoint = Checkpoint()
    saved_attempt = None
    if state_file.exists():
        saved = json.loads(state_file.read_text(encoding="utf-8"))
        if saved["approval_sha256"] != fingerprint:
            parser.error("Checkpoint approval or candidate changed")
        saved_attempt = saved.get("running_attempt")
        data = saved["checkpoint"]
        data["attempted"] = tuple(data["attempted"])
        data["recovery_floors"] = tuple(map(tuple, data.get("recovery_floors", ())))
        data["unresolved_quota"] = tuple(map(tuple, data.get("unresolved_quota", ())))
        checkpoint = Checkpoint(**data)

    readers = approval.get("quota_readers", {})
    for name, path in readers.items():
        if name not in {"codex", "copilot"} or not Path(path).is_absolute() or Path(path).suffix.lower() != ".exe":
            parser.error("Use an approved absolute Codex or Copilot executable for quota reads")
    codex_app_binding = approval.get("codex_app_binding")
    if codex_app_binding is not None and (
        not isinstance(codex_app_binding, str) or not codex_app_binding.strip()
    ):
        parser.error("Codex app status requires a trusted host binding")
    claude_stream = approval.get("claude_stream", False)
    if type(claude_stream) is not bool:
        parser.error("claude_stream must be boolean")
    if any("claude" in stage.providers for stage in stages) and approval.get("claude_included_usage_only") is not True:
        parser.error("Verify Claude subscription authentication and disabled paid overage")
    claude_cache = root / "claude_quota.json"
    observations = {}

    def read_status(provider):
        snapshot = json.loads(args.status.read_text(encoding="utf-8"))
        host = snapshot.get(provider, {})
        if provider in readers:
            observations[provider] = read_provider(provider, readers[provider])
        now = int(time())
        if provider == "codex" and codex_app_binding is not None:
            observed = host.get("observed_at")
            snapshot = host.get("snapshot")
            if (host.get("binding") != codex_app_binding or type(observed) is not int
                    or not 0 <= now - observed <= 300 or not isinstance(snapshot, dict)):
                return ProviderStatus("unknown")
            official = codex_status(snapshot, observed)
            if provider in readers:
                direct = observations[provider]
                if direct.state != "unknown" and (
                    direct.state != official.state
                    or (direct.state == "exhausted" and direct.recovery_at != official.recovery_at)
                ):
                    return ProviderStatus("unknown")
            return official
        if provider in readers:
            return provider_status(asdict(observations[provider]), now)
        if provider == "claude" and claude_stream and claude_cache.exists():
            record = json.loads(claude_cache.read_text(encoding="utf-8"))
            command = approval["stages"][checkpoint.index]["commands"][provider]
            if (record.get("approval_sha256") == fingerprint
                    and record.get("command") == command):
                return preferred_status(host, record["status"], int(time()))
        return provider_status(host, int(time()))

    def status(provider):
        started = perf_counter()
        state = None
        try:
            result = read_status(provider)
            state = result.state
            return result
        finally:
            report("status_check", checkpoint.index, provider, None, {
                "status": state,
                "status_duration_ms": round((perf_counter() - started) * 1000),
            })

    def execute(_, provider):
        if int(time()) >= approval["expires_at"] or args.approval.read_bytes() != raw:
            raise RuntimeError("Approval changed before invocation")
        output = root / f"result_{checkpoint.index}.json"
        if output.exists():
            raise RuntimeError("An existing result requires reconciliation")
        # Dedicated directory, no shell and no untrusted arguments. The host must
        # separately set tool/read scope and the selected model in approved argv.
        item = approval["stages"][checkpoint.index]
        argv = item["commands"][provider]
        def report_usage(telemetry, model_duration_ms, termination_reason):
            report("usage", checkpoint.index, provider, None, {
                **dict.fromkeys(("actual_model", "actual_reasoning_effort", "tokens",
                                 "usage_source", "settings_source")),
                **(telemetry or {}),
                "model_duration_ms": model_duration_ms,
                "termination_reason": termination_reason,
            })

        started = time()
        model_started = perf_counter()
        try:
            run = subprocess.run(argv, cwd=root, capture_output=True, timeout=120,
                                 encoding="utf-8", errors="replace")
        except subprocess.TimeoutExpired:
            report_usage(None, round((perf_counter() - model_started) * 1000), "timeout")
            raise
        except KeyboardInterrupt:
            report_usage(None, round((perf_counter() - model_started) * 1000), "interrupted")
            raise
        except OSError:
            report_usage(None, None, "launch_error")
            raise
        model_duration_ms = round((perf_counter() - model_started) * 1000)
        termination_reason = "completed" if run.returncode == 0 else "nonzero_exit"
        structured = provider in item.get("telemetry_providers", [])
        telemetry = {}
        try:
            if structured or (provider == "claude" and claude_stream):
                telemetry = observed_telemetry(provider, run.stdout, started, time())
        finally:
            report_usage(telemetry, model_duration_ms, termination_reason)
        observed = None
        if provider == "claude" and claude_stream:
            events = [json.loads(line) for line in run.stdout.splitlines() if line.strip()]
            observed = claude_status(events, int(time()))
            if observed.state != "available":
                observed = replace(observed, observed_at=int(time()))
                write_json(claude_cache, {"approval_sha256": fingerprint, "command": argv,
                                         "status": asdict(observed)})
            if observed.state == "exhausted" and all(
                e.get("type") in {"system", "rate_limit_event", "result"} for e in events
            ) and not any(e.get("subtype") == "success" for e in events):
                raise QuotaFailure(observed.recovery_at, observed_at=observed.observed_at)
            if observed.state != "available":
                raise RuntimeError("Claude admission or output could not be confirmed")
            result_events = [e for e in events if e.get("type") == "result"]
            answer = result_events[-1].get("result") if result_events else None
            if not isinstance(answer, str) or not answer.strip():
                raise RuntimeError("Claude returned no answer")
            output_text = answer
        elif structured and provider in {"codex", "copilot"}:
            output_text = structured_answer(provider, run.stdout)
        else:
            output_text = run.stdout
        if run.returncode != 0:
            # Reconcile a possibly started CLI run before any later handoff.
            raise RuntimeError("CLI failure requires reconciliation")
        if not output_text.strip():
            raise RuntimeError("Empty result")
        completed_at = int(time())
        write_json(output, {"approval_sha256": fingerprint, "provider": provider,
                            "stage_index": checkpoint.index, "completed_at": completed_at,
                            "output": output_text, "telemetry": telemetry or None,
                            "attempt_id": attempt["attempt_id"]})
        if observed is not None:
            try:
                write_json(claude_cache, {"approval_sha256": fingerprint, "command": argv,
                                         "status": asdict(observed)})
            except Exception as exc:
                raise ResultSavedError("Claude cache write failed after result persistence") from exc
        return completed_at

    journal = root / "stage_events.jsonl"
    journal_warning = False
    attempt = {}

    def report(phase, index, provider, retry_at, extra=None):
        nonlocal journal_warning
        event = {
            "at": int(time()),
            "approval_sha256": fingerprint,
            "stage_index": index,
            "phase": phase,
            "provider": provider,
            "retry_at": retry_at,
            "checkpoint_file": state_file.name,
            **attempt,
            **(extra or {}),
        }
        try:
            with journal.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(event) + "\n")
        except OSError:
            if not journal_warning:
                print("Could not append stage history; checkpoint saved", file=sys.stderr)
                journal_warning = True

    def save(cp, *, reconciled=False):
        envelope = {"approval_sha256": fingerprint, "checkpoint": asdict(cp)}
        if cp.phase == "running":
            attempt.update(attempt_id=uuid4().hex, attempt_stage_index=cp.index,
                           attempt_provider=cp.provider, started_at=int(time()))
            envelope["running_attempt"] = {**attempt, "owner_pid": os.getpid()}
        write_json(state_file, envelope)
        terminal = cp.phase in {"ready", "done", "quota", "blocked"} and bool(attempt)
        details = {}
        if terminal:
            details["outcome"] = {"ready": "completed", "done": "completed",
                                  "quota": "quota_exhausted", "blocked": "blocked"}[cp.phase]
            if details["outcome"] == "completed":
                details["result_file"] = f"result_{attempt['attempt_stage_index']}.json"
                if reconciled:
                    details["reconciled"] = True
        report(cp.phase, cp.index, cp.provider, cp.retry_at, details)
        if terminal:
            attempt.clear()

    def reconcile_running():
        if (checkpoint.phase != "running" or not isinstance(saved_attempt, dict)
                or not 0 <= checkpoint.index < len(stages)
                or checkpoint.provider not in stages[checkpoint.index].providers):
            return None
        attempt_id = saved_attempt.get("attempt_id")
        started_at = saved_attempt.get("started_at")
        if (not isinstance(attempt_id, str) or not attempt_id
                or saved_attempt.get("attempt_stage_index") != checkpoint.index
                or saved_attempt.get("attempt_provider") != checkpoint.provider
                or type(started_at) is not int):
            return None
        try:
            result = json.loads((root / f"result_{checkpoint.index}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(result, dict):
            return None
        completed_at = result.get("completed_at")
        answer = result.get("output")
        if (result.get("approval_sha256") != fingerprint
                or result.get("provider") != checkpoint.provider
                or result.get("stage_index") != checkpoint.index
                or result.get("attempt_id") != attempt_id
                or type(completed_at) is not int or not started_at <= completed_at <= int(time())
                or not isinstance(answer, str) or not answer.strip()):
            return None
        index = checkpoint.index + 1
        attempt.update(attempt_id=attempt_id, attempt_stage_index=checkpoint.index,
                       attempt_provider=checkpoint.provider, started_at=started_at)
        recovered = replace(
            checkpoint, index=index, phase="done" if index == len(stages) else "ready",
            provider=None, attempted=(), retry_at=None, detail="Recovered previously saved result",
            stage_boundary_at=completed_at,
        )
        save(recovered, reconciled=True)
        return recovered

    if checkpoint.phase == "running" and isinstance(saved_attempt, dict):
        if not owner_finished(saved_attempt.get("owner_pid")):
            print("running Previous writer has not been confirmed stopped", flush=args.wait)
            return 1

    recovered = reconcile_running()
    if recovered is not None:
        checkpoint = recovered
        print(checkpoint.phase, checkpoint.detail, flush=args.wait)
        if not args.wait or checkpoint.phase == "done":
            return 0

    recovery_rechecks = 0
    while True:
        now = int(time())
        checkpoint = run_next(stages, checkpoint, now, status, execute, save,
                              clock=lambda: int(time()))
        print(checkpoint.phase, checkpoint.detail, flush=args.wait)
        if not args.wait or checkpoint.phase not in {"ready", "deferred"}:
            break
        if checkpoint.phase == "deferred":
            retry_at = checkpoint.retry_at
            if retry_at is None:
                break
            if retry_at <= now:
                if recovery_rechecks < 3 and any(
                    floor == retry_at for _, floor in checkpoint.recovery_floors
                ):
                    recovery_rechecks += 1
                    retry_at = now + 30
                else:
                    retry_at = min((
                        floor for provider, floor in checkpoint.recovery_floors
                        if provider in stages[checkpoint.index].providers and floor > now
                    ), default=None)
                    if retry_at is None:
                        break
                    recovery_rechecks = 0
            while (remaining := min(retry_at, approval["expires_at"]) - time()) > 0:
                sleep(min(remaining, 60))
        if int(time()) >= approval["expires_at"] or args.approval.read_bytes() != raw:
            parser.error("Approval changed or expired before resuming")
    if args.wait:
        return 0 if checkpoint.phase == "done" else 1
    return 0 if checkpoint.phase in {"ready", "done", "deferred"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
