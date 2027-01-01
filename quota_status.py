"""Read provider quota signals without interpreting model output as telemetry."""

import argparse
import asyncio
from dataclasses import asdict
from datetime import datetime
import json
from pathlib import Path
from queue import Empty, Queue
import subprocess
from threading import Thread
from time import time

from handoff_runner import ProviderStatus


def _reset(value):
    return value if type(value) is int and value > 0 else None


def codex_status(result, now):
    buckets = result.get("rateLimitsByLimitId") or {}
    bucket = buckets.get("codex") if buckets else result.get("rateLimits")
    if not isinstance(bucket, dict) or bucket.get("limitId") != "codex":
        return ProviderStatus("unknown")
    if bucket.get("spendControlReached") is True:
        return ProviderStatus("unknown")
    windows = [bucket[key] for key in ("primary", "secondary") if bucket.get(key) is not None]
    if not windows or any(not isinstance(w, dict) or type(w.get("usedPercent")) not in
                          (int, float) or not 0 <= w["usedPercent"] <= 100 for w in windows):
        return ProviderStatus("unknown")
    full = [w for w in windows if w["usedPercent"] >= 100]
    allowed = result.get("ordinaryUsageAllowed")
    if full and allowed is False:
        resets = [_reset(w.get("resetsAt")) for w in full]
        return ProviderStatus("exhausted", max(resets) if all(resets) else None, now)
    if not full and allowed is True:
        return ProviderStatus("available", observed_at=now)
    return ProviderStatus("unknown")


def copilot_status(snapshot, now):
    if (snapshot is None or type(snapshot.entitlement_requests) is not int
            or snapshot.entitlement_requests < -1 or snapshot.entitlement_requests == 0
            or type(snapshot.is_unlimited_entitlement) is not bool):
        return ProviderStatus("unknown")
    remaining = snapshot.remaining_percentage
    if type(remaining) not in (int, float) or not 0 <= remaining <= 100:
        return ProviderStatus("unknown")
    if remaining > 0 or snapshot.is_unlimited_entitlement:
        return ProviderStatus("available", observed_at=now)
    reset = None
    if snapshot.reset_date:
        try:
            dt = datetime.fromisoformat(snapshot.reset_date)
            if dt.tzinfo is not None:
                reset = int(dt.timestamp())
        except ValueError:
            pass
    return ProviderStatus("exhausted", reset, now)


def claude_status(events, now):
    """Normalize trusted Claude CLI JSONL for this exact invocation/model."""
    signals = {}
    included = {"five_hour", "seven_day", "seven_day_opus", "seven_day_sonnet"}
    result = None
    for event in events:
        if event.get("type") == "rate_limit_event":
            quota = event.get("rate_limit_info") or {}
            window = quota.get("rateLimitType")
            if quota.get("isUsingOverage") is not False or window not in included:
                return ProviderStatus("unknown")
            signals[window] = quota
        elif event.get("type") == "result":
            result = event
    denied = [q for q in signals.values() if q.get("status") == "rejected"]
    if denied:
        resets = [_reset(q.get("resetsAt")) for q in denied]
        return ProviderStatus("exhausted", max(resets) if all(resets) else None, now)
    if (signals and all(q.get("status") in {"allowed", "allowed_warning"} for q in signals.values())
            and result and result.get("subtype") == "success" and result.get("is_error") is False):
        return ProviderStatus("available", observed_at=now)
    return ProviderStatus("unknown")


def read_codex(executable):
    """Read one RPC result over stdio; keep stdin open until it arrives."""
    with subprocess.Popen([executable, "app-server"], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          text=True, encoding="utf-8") as proc:
        messages = Queue()

        def read():
            for line in proc.stdout:
                messages.put(line)
            messages.put(None)

        Thread(target=read, daemon=True).start()
        def send(message):
            proc.stdin.write(json.dumps(message) + "\n")
            proc.stdin.flush()
        def response(request_id):
            deadline = time() + 15
            while time() < deadline:
                line = messages.get(timeout=max(0, deadline - time()))
                if line is None:
                    break
                data = json.loads(line)
                if data.get("id") == request_id:
                    return data.get("result") or {}
            return {}
        try:
            send({"id": 1, "method": "initialize",
                  "params": {"clientInfo": {"name": "agentic-quota", "version": "1"}}})
            if not response(1):
                return ProviderStatus("unknown")
            send({"method": "initialized"})
            send({"id": 2, "method": "account/rateLimits/read", "params": {}})
            return codex_status(response(2), int(time()))
        except (Empty, OSError, ValueError):
            return ProviderStatus("unknown")
        finally:
            if proc.poll() is None:
                proc.kill()


async def read_copilot(executable):
    from copilot import CopilotClient, RuntimeConnection
    from copilot.generated.rpc import AccountGetQuotaRequest
    async with CopilotClient(connection=RuntimeConnection.for_stdio(path=executable),
                             use_logged_in_user=True) as client:
        quota = await client.rpc.account.get_quota(AccountGetQuotaRequest())
        return copilot_status(quota.quota_snapshots.get("premium_interactions"), int(time()))


def read_provider(provider, executable):
    try:
        if provider == "codex":
            return read_codex(executable)
        if provider == "copilot":
            return asyncio.run(asyncio.wait_for(read_copilot(executable), timeout=25))
    except Exception:
        # Credentials, SDK errors and timeouts are not exhaustion. Keep diagnostics private.
        return ProviderStatus("unknown")
    raise ValueError("Unsupported quota reader")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("provider", choices=("codex", "copilot"))
    parser.add_argument("executable", type=Path, help="Trusted official CLI executable")
    args = parser.parse_args()
    executable = str(args.executable.resolve(strict=True))
    state = read_provider(args.provider, executable)
    print(json.dumps({args.provider: asdict(state)}))


if __name__ == "__main__":
    main()
