from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from quota_status import claude_status, codex_status, copilot_status
from handoff_runner import ProviderStatus
from local_advisory import main, preferred_status


class QuotaTests(TestCase):
    def test_claude_metadata_alone_is_not_a_completed_stage(self):
        with TemporaryDirectory(dir=Path.cwd()) as directory:
            root = Path(directory)
            approval, status = root / "approval.json", root / "status.json"
            events = [
                {"type": "rate_limit_event", "rate_limit_info": {"status": "allowed",
                 "rateLimitType": "five_hour", "isUsingOverage": False}},
                {"type": "result", "subtype": "success", "is_error": False, "result": " "},
            ]
            command = [sys.executable, "-c", "print(" + repr("\n".join(map(json.dumps, events))) + ")"]
            approval.write_text(json.dumps({"task_id": "claude-result", "candidate": "fixed",
                "approved": True, "expires_at": 500, "claude_stream": True,
                "claude_included_usage_only": True, "stages": [{"role": "research",
                "providers": ["claude"], "commands": {"claude": command}}]}))
            status.write_text('{"claude":{"state":"available","observed_at":100}}')
            with patch.object(sys, "argv", ["runner", str(approval), str(status), str(root)]), patch(
                "local_advisory.time", return_value=100
            ):
                self.assertEqual(main(), 1)
            self.assertFalse((root / "result_0.json").exists())
            self.assertFalse((root / "claude_quota.json").exists())
    def test_reader_integration_waits_then_runs_only_recovered_provider(self):
        with TemporaryDirectory(dir=Path.cwd()) as directory:
            root = Path(directory)
            approval = root / "approval.json"
            status = root / "status.json"
            status.write_text("{}")
            commands = {p: [sys.executable, "-c", f"print('{p}')"]
                        for p in ("codex", "copilot")}
            approval.write_text(json.dumps({
                "task_id": "quota-test", "candidate": "fixed", "approved": True,
                "expires_at": 500, "quota_readers": dict.fromkeys(commands, sys.executable),
                "stages": [{"role": "research", "providers": list(commands),
                            "commands": commands}],
            }))
            with patch.object(sys, "argv", ["runner", str(approval), str(status), str(root)]):
                with patch("local_advisory.time", return_value=100), patch(
                    "local_advisory.read_provider", side_effect=[
                        ProviderStatus("exhausted", 300, 100),
                        ProviderStatus("exhausted", 200, 100)
                    ]):
                    self.assertEqual(main(), 0)
                self.assertFalse((root / "result_0.json").exists())
                with patch("local_advisory.time", return_value=201), patch(
                    "local_advisory.read_provider", side_effect=[
                        ProviderStatus("exhausted", 300, 201),
                        ProviderStatus("available", observed_at=201)
                    ]):
                    self.assertEqual(main(), 0)
                self.assertEqual(json.loads((root / "result_0.json").read_text())["provider"],
                                 "copilot")

    # ◆BM◆ 자동 재개 통합 검증 | 공식 한도 복구, 단일 호출
    def test_wait_resumes_from_saved_checkpoint_after_official_reset(self):
        with TemporaryDirectory(dir=Path.cwd()) as directory:
            root = Path(directory)
            approval, status = root / "approval.json", root / "status.json"
            status.write_text("{}")
            command = [sys.executable, "-c", "print('answer')"]
            approval.write_text(json.dumps({
                "task_id": "auto-resume", "candidate": "fixed", "approved": True,
                "expires_at": 500, "quota_readers": {"codex": sys.executable},
                "stages": [{"role": "research", "providers": ["codex"],
                            "commands": {"codex": command}}],
            }))
            now, reset = 100, 225
            checkpoint = root / "checkpoint.json"
            result = root / "result_0.json"

            def read_quota(provider, executable):
                if now < reset:
                    return ProviderStatus("exhausted", reset, now)
                return ProviderStatus("available", observed_at=now)

            def advance(seconds):
                nonlocal now
                execute.assert_not_called()
                self.assertFalse(result.exists())
                saved = json.loads(checkpoint.read_text())["checkpoint"]
                self.assertEqual((saved["phase"], saved["retry_at"]), ("deferred", reset))
                self.assertLessEqual(0 < seconds and seconds, min(60, reset - now))
                self.assertGreater(seconds, 0)
                now += seconds

            with (
                patch.object(sys, "argv", ["runner", str(approval), str(status), str(root), "--wait"]),
                patch("local_advisory.time", side_effect=lambda: now),
                patch("local_advisory.sleep", side_effect=advance) as wait,
                patch("local_advisory.read_provider", side_effect=read_quota) as read,
                patch("local_advisory.subprocess.run", return_value=SimpleNamespace(
                    returncode=0, stdout="answer"
                )) as execute,
            ):
                self.assertEqual(main(), 0)
            self.assertEqual(now, reset)
            self.assertGreater(wait.call_count, 1)
            self.assertEqual(read.call_count, 2)
            execute.assert_called_once()
            self.assertEqual(json.loads(result.read_text())["output"], "answer")
            self.assertEqual(json.loads(checkpoint.read_text())["checkpoint"]["phase"], "done")

    def test_wait_exits_nonzero_when_fresh_status_is_unknown_after_reset(self):
        with TemporaryDirectory(dir=Path.cwd()) as directory:
            root = Path(directory)
            approval, status = root / "approval.json", root / "status.json"
            executable = str(root / "codex.exe")
            status.write_text("{}")
            approval.write_text(json.dumps({
                "task_id": "unknown-after-reset", "candidate": "fixed", "approved": True,
                "expires_at": 500, "quota_readers": {"codex": executable},
                "stages": [{"role": "research", "providers": ["codex"],
                            "commands": {"codex": [executable]}}],
            }))
            now, reset = 100, 150
            reads = 0

            def read_quota(provider, executable):
                nonlocal reads
                reads += 1
                if reads == 1:
                    return ProviderStatus("exhausted", reset, now)
                return ProviderStatus("unknown", observed_at=now)

            def advance(seconds):
                nonlocal now
                now += seconds

            with (
                patch.object(sys, "argv", ["runner", str(approval), str(status), str(root), "--wait"]),
                patch("local_advisory.time", side_effect=lambda: now),
                patch("local_advisory.sleep", side_effect=advance) as wait,
                patch("local_advisory.read_provider", side_effect=read_quota) as read,
                patch("local_advisory.subprocess.run") as execute,
            ):
                exit_code = main()
            self.assertEqual([item.args[0] for item in wait.call_args_list], [50, 30, 30, 30])
            self.assertEqual(read.call_count, 5)
            execute.assert_not_called()
            saved = json.loads((root / "checkpoint.json").read_text())["checkpoint"]
            self.assertEqual((saved["phase"], saved["retry_at"]), ("deferred", reset))
            self.assertEqual(exit_code, 1)

    def test_latest_host_status_overrides_cached_success(self):
        cached = {"state": "available", "observed_at": 100}
        for state in ("exhausted", "unknown"):
            for observed in (100, 101):
                self.assertEqual(preferred_status(
                    {"state": state, "observed_at": observed}, cached, 110).state, state)
        self.assertEqual(preferred_status({}, cached, 110).state, "available")
        denied = {"state": "exhausted", "observed_at": 100, "recovery_at": 300}
        self.assertEqual(preferred_status(cached, denied, 110).recovery_at, 300)
        self.assertEqual(preferred_status(dict(denied, observed_at=111), cached, 110).state,
                         "unknown")
    def test_codex_requires_admission_and_latest_blocking_reset(self):
        snapshot = {"ordinaryUsageAllowed": False, "rateLimits": {
            "limitId": "codex", "primary": {"usedPercent": 100, "resetsAt": 200},
            "secondary": {"usedPercent": 100, "resetsAt": 300}}}
        self.assertEqual(codex_status(snapshot, 100).recovery_at, 300)
        snapshot["rateLimits"]["secondary"]["resetsAt"] = None
        self.assertEqual(codex_status(snapshot, 100).state, "exhausted")
        self.assertIsNone(codex_status(snapshot, 100).recovery_at)
        del snapshot["ordinaryUsageAllowed"]
        self.assertEqual(codex_status(snapshot, 100).state, "unknown")

    def test_copilot_never_selects_paid_overage_at_zero(self):
        snap = SimpleNamespace(entitlement_requests=300, remaining_percentage=0,
                               is_unlimited_entitlement=False,
                               reset_date="2026-12-28T01:00:00Z",
                               overage_allowed_with_exhausted_quota=True)
        self.assertEqual(copilot_status(snap, 100).state, "exhausted")
        self.assertIsNotNone(copilot_status(snap, 100).recovery_at)
        snap.entitlement_requests = 0
        self.assertEqual(copilot_status(snap, 100).state, "unknown")
        snap.entitlement_requests = None
        snap.remaining_percentage = 10
        self.assertEqual(copilot_status(snap, 100).state, "unknown")
        snap.entitlement_requests = 300
        snap.is_unlimited_entitlement = "false"
        self.assertEqual(copilot_status(snap, 100).state, "unknown")

    def test_claude_only_trusts_typed_events(self):
        event = {"type": "rate_limit_event", "rate_limit_info": {
            "status": "rejected", "rateLimitType": "five_hour", "resetsAt": 200,
            "isUsingOverage": False}}
        self.assertEqual(claude_status([event], 100).recovery_at, 200)
        self.assertEqual(claude_status([{"type": "assistant", "text": event}], 100).state, "unknown")
        event["rate_limit_info"]["status"] = "allowed"
        self.assertEqual(claude_status([event], 100).state, "unknown")
        result = {"type": "result", "subtype": "success", "is_error": False}
        self.assertEqual(claude_status([event, result], 100).state, "available")
        event["rate_limit_info"]["isUsingOverage"] = True
        self.assertEqual(claude_status([event, result], 100).state, "unknown")
        event["rate_limit_info"].update(isUsingOverage=False, rateLimitType="overage")
        self.assertEqual(claude_status([event, result], 100).state, "unknown")
