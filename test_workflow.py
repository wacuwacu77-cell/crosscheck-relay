from unittest import TestCase
from unittest.mock import patch
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import sys

from handoff_runner import Checkpoint, ProviderStatus, QuotaFailure, Stage, run_next
from local_advisory import main as run_local, provider_status
from stage_planner import plan


class WorkflowTests(TestCase):
    def test_reopens_quota_checkpoint_after_fresh_recovery(self):
        stages = (Stage("research", ("codex", "claude")),)
        saved = Checkpoint(phase="quota", provider="codex", attempted=("codex",),
                           recovery_floors=(("codex", 200),))
        calls = []
        finished = run_next(stages, saved, 201,
                            lambda _: ProviderStatus("available", observed_at=201),
                            lambda _, p: calls.append(p), lambda _: None)
        self.assertEqual(finished.phase, "done")
        self.assertEqual(calls, ["codex"])

    def test_earlier_official_reset_updates_existing_wait_with_unknown_provider(self):
        stages = (Stage("research", ("codex", "claude", "copilot")),)
        saved = Checkpoint(phase="deferred", retry_at=500, recovery_floors=(("codex", 500),))
        states = {"codex": ProviderStatus("exhausted", 500, 100),
                  "claude": ProviderStatus("exhausted", 200, 110),
                  "copilot": ProviderStatus("unknown")}
        result = run_next(stages, saved, 110, states.get,
                          lambda *_: self.fail("dispatched"), lambda _: None)
        self.assertEqual(result.retry_at, 200)
    def test_missing_reset_does_not_retry_on_pre_failure_status(self):
        stages = (Stage("research", ("codex", "claude")),)
        calls = []

        def execute(_, provider):
            calls.append(provider)
            if provider == "codex":
                raise QuotaFailure()

        def status(provider):
            return (ProviderStatus("available", observed_at=90) if provider == "codex"
                    else ProviderStatus("exhausted", 300, 90))

        cp = run_next(stages, Checkpoint(), 100, status, execute, lambda _: None)
        cp = run_next(stages, cp, 101, status, execute, lambda _: None)
        self.assertEqual(calls, ["codex"])
        cp = run_next(stages, cp, 301, lambda p:
                      ProviderStatus("available", observed_at=301) if p == "claude"
                      else status(p), execute, lambda _: None)
        self.assertEqual(cp.phase, "done")
        self.assertEqual(calls, ["codex", "claude"])
    def test_local_checkpoint_reopens_and_checks_fresh_recovery(self):
        with TemporaryDirectory(dir=Path.cwd()) as folder:
            root = Path(folder)
            approval, status = root / "approval.json", root / "status.json"
            approval.write_text(json.dumps({
                "task_id": "test", "candidate": "snapshot", "approved": True,
                "expires_at": 500, "stages": [{"role": "research", "providers": ["codex"],
                    "commands": {"codex": [sys.executable, "-c", "print('result')"]}}],
            }), encoding="utf-8")
            status.write_text('{"codex":{"state":"exhausted","observed_at":100,"recovery_at":200}}')
            with patch.object(sys, "argv", ["runner", str(approval), str(status), str(root)]):
                for now in (100, 199, 200):
                    with patch("local_advisory.time", return_value=now):
                        self.assertEqual(run_local(), 0)
                    self.assertFalse((root / "result_0.json").exists())
                status.write_text('{"codex":{"state":"available","observed_at":190}}')
                with patch("local_advisory.time", return_value=201):
                    self.assertEqual(run_local(), 0)
                self.assertFalse((root / "result_0.json").exists())
                status.write_text('{"codex":{"state":"available","observed_at":200}}')
                with patch("local_advisory.time", return_value=201):
                    self.assertEqual(run_local(), 0)
                    self.assertEqual(run_local(), 0)
                self.assertEqual(json.loads((root / "result_0.json").read_text())["output"].strip(),
                                 "result")
        self.assertEqual(provider_status({"state": "available", "observed_at": 100}, 401).state,
                         "unknown")

    def test_wait_reschedules_when_first_provider_reset_leaves_status_unknown(self):
        with TemporaryDirectory(dir=Path.cwd()) as folder:
            root = Path(folder)
            approval, status = root / "approval.json", root / "status.json"
            providers = ("codex", "copilot")
            readers = {provider: str(root / f"{provider}.exe") for provider in providers}
            commands = {provider: [readers[provider]] for provider in providers}
            approval.write_text(json.dumps({
                "task_id": "wait-for-codex", "candidate": "snapshot", "approved": True,
                "expires_at": 500, "quota_readers": readers,
                "stages": [{"role": "research", "providers": providers, "commands": commands}],
            }), encoding="utf-8")
            status.write_text("{}", encoding="utf-8")
            now = 100
            observations = []
            invocations = []

            def read_quota(provider, _):
                observations.append((now, provider))
                reset = 300 if provider == "codex" else 200
                if now < reset:
                    return ProviderStatus("exhausted", reset, now)
                return ProviderStatus("available" if provider == "codex" else "unknown",
                                      observed_at=now)

            def advance(seconds):
                nonlocal now
                now += seconds

            def execute(argv, **_):
                invocations.append((now, argv))
                return SimpleNamespace(returncode=0, stdout="result")

            with (
                patch.object(sys, "argv", ["runner", str(approval), str(status), str(root), "--wait"]),
                patch("local_advisory.time", side_effect=lambda: now),
                patch("local_advisory.sleep", side_effect=advance),
                patch("local_advisory.read_provider", side_effect=read_quota),
                patch("local_advisory.subprocess.run", side_effect=execute),
            ):
                exit_code = run_local()

            self.assertIn((200, "copilot"), observations)
            self.assertEqual(invocations, [(300, commands["codex"])])
            self.assertEqual(exit_code, 0)
            saved = json.loads((root / "checkpoint.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["checkpoint"]["phase"], "done")

    def test_wait_rechecks_each_later_reset_then_stops(self):
        with TemporaryDirectory(dir=Path.cwd()) as folder:
            root = Path(folder)
            approval, status = root / "approval.json", root / "status.json"
            providers = ("codex", "copilot")
            readers = {provider: str(root / f"{provider}.exe") for provider in providers}
            commands = {provider: [readers[provider]] for provider in providers}
            approval.write_text(json.dumps({
                "task_id": "wait-for-each-reset", "candidate": "snapshot", "approved": True,
                "expires_at": 5000, "quota_readers": readers,
                "stages": [{"role": "research", "providers": providers, "commands": commands}],
            }), encoding="utf-8")
            status.write_text("{}", encoding="utf-8")
            now = 100
            observations = []

            def read_quota(provider, _):
                observations.append((now, provider))
                reset = 900 if provider == "codex" else 200
                if now < reset:
                    return ProviderStatus("exhausted", reset, now)
                return ProviderStatus("unknown", observed_at=now)

            def advance(seconds):
                nonlocal now
                now += seconds

            with (
                patch.object(sys, "argv", ["runner", str(approval), str(status), str(root), "--wait"]),
                patch("local_advisory.time", side_effect=lambda: now),
                patch("local_advisory.sleep", side_effect=advance),
                patch("local_advisory.read_provider", side_effect=read_quota),
                patch("local_advisory.subprocess.run") as execute,
            ):
                exit_code = run_local()

            execute.assert_not_called()
            self.assertEqual(exit_code, 1)
            saved = json.loads((root / "checkpoint.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["checkpoint"]["phase"], "deferred")
            self.assertEqual(sorted({observed for observed, _ in observations}),
                             [100, 200, 230, 260, 290, 900, 930, 960, 990])

    def test_wait_ignores_later_reset_of_provider_outside_current_stage(self):
        with TemporaryDirectory(dir=Path.cwd()) as folder:
            root = Path(folder)
            approval, status = root / "approval.json", root / "status.json"
            codex_command = [str(root / "codex.exe")]
            copilot_command = [str(root / "copilot.exe")]
            approval.write_text(json.dumps({
                "task_id": "ignore-outside-stage-reset", "candidate": "snapshot",
                "approved": True, "expires_at": 20000,
                "quota_readers": {"codex": codex_command[0],
                                  "copilot": copilot_command[0]},
                "stages": [
                    {"role": "research", "providers": ["codex", "copilot"],
                     "commands": {"codex": codex_command, "copilot": copilot_command}},
                    {"role": "plan", "providers": ["codex"],
                     "commands": {"codex": codex_command}},
                ],
            }), encoding="utf-8")
            status.write_text("{}", encoding="utf-8")
            now = 100
            invocations = []

            def read_quota(provider, _):
                if provider == "copilot":
                    return ProviderStatus("exhausted", 9000, now)
                if not invocations:
                    if now < 200:
                        return ProviderStatus("exhausted", 200, now)
                    return ProviderStatus("available", observed_at=now)
                if now < 300:
                    return ProviderStatus("exhausted", 300, now)
                return ProviderStatus("unknown", observed_at=now)

            def advance(seconds):
                nonlocal now
                now += seconds

            def execute(argv, **_):
                invocations.append((now, argv))
                return SimpleNamespace(returncode=0, stdout="result")

            with (
                patch.object(sys, "argv", ["runner", str(approval), str(status), str(root), "--wait"]),
                patch("local_advisory.time", side_effect=lambda: now),
                patch("local_advisory.sleep", side_effect=advance),
                patch("local_advisory.read_provider", side_effect=read_quota),
                patch("local_advisory.subprocess.run", side_effect=execute),
            ):
                exit_code = run_local()

            self.assertEqual(invocations, [(200, codex_command)])
            self.assertEqual(exit_code, 1)
            self.assertEqual(now, 390)
            saved = json.loads((root / "checkpoint.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["checkpoint"]["index"], 1)
            self.assertEqual(saved["checkpoint"]["phase"], "deferred")

    def test_local_stage_completion_excludes_cached_denial_observed_during_stage(self):
        with TemporaryDirectory(dir=Path.cwd()) as folder:
            root = Path(folder)
            approval, status = root / "approval.json", root / "status.json"
            providers = ("claude", "codex")
            commands = {provider: [str(root / f"{provider}.exe")] for provider in providers}
            approval.write_text(json.dumps({
                "task_id": "quota-boundary", "candidate": "snapshot", "approved": True,
                "expires_at": 500, "claude_stream": True, "claude_included_usage_only": True,
                "stages": [{"role": role, "providers": providers, "commands": commands}
                           for role in ("research", "plan")],
            }), encoding="utf-8")
            status.write_text(json.dumps({provider: {"state": "available", "observed_at": 100}
                                          for provider in providers}), encoding="utf-8")
            now = 100
            calls = []

            def execute(argv, **_):
                nonlocal now
                calls.append(argv)
                if argv == commands["claude"]:
                    now = 102
                    return SimpleNamespace(returncode=1, stdout='{"type":"rate_limit_event"}')
                now = 103
                return SimpleNamespace(returncode=0, stdout="research result")

            with (
                patch.object(sys, "argv", ["runner", str(approval), str(status), str(root)]),
                patch("local_advisory.time", side_effect=lambda: now),
                patch("local_advisory.claude_status", return_value=ProviderStatus("exhausted")),
                patch("local_advisory.subprocess.run", side_effect=execute),
            ):
                self.assertEqual(run_local(), 0)
                cached = json.loads((root / "claude_quota.json").read_text(encoding="utf-8"))
                self.assertEqual(cached["status"]["observed_at"], 102)
                now = 105
                self.assertEqual(run_local(), 1)

            self.assertEqual(calls, [commands["claude"], commands["codex"]])
            saved = json.loads((root / "checkpoint.json").read_text(encoding="utf-8"))["checkpoint"]
            self.assertEqual((saved["index"], saved["phase"], saved["stage_boundary_at"]),
                             (1, "blocked", 103))

    def test_stale_host_reset_cannot_clear_newer_claude_denial_for_different_command(self):
        with TemporaryDirectory(dir=Path.cwd()) as folder:
            root = Path(folder)
            approval, status = root / "approval.json", root / "status.json"
            providers = ("claude", "codex")
            claude = str(root / "claude.exe")
            codex = str(root / "codex.exe")
            approval.write_text(json.dumps({
                "task_id": "quota-observed-at", "candidate": "snapshot", "approved": True,
                "expires_at": 500, "claude_stream": True, "claude_included_usage_only": True,
                "stages": [{"role": role, "providers": providers,
                            "commands": {"claude": [claude, role], "codex": [codex, role]}}
                           for role in ("research", "plan")],
            }), encoding="utf-8")
            snapshot = {p: {"state": "available", "observed_at": 100} for p in providers}
            status.write_text(json.dumps(snapshot), encoding="utf-8")
            now, calls = 100, []

            def execute(argv, **_):
                nonlocal now
                calls.append(argv)
                if argv[0] == claude:
                    now = 120
                    return SimpleNamespace(returncode=1, stdout='{"type":"rate_limit_event"}')
                now = 125
                return SimpleNamespace(returncode=0, stdout="research result")

            with (
                patch.object(sys, "argv", ["runner", str(approval), str(status), str(root)]),
                patch("local_advisory.time", side_effect=lambda: now),
                patch("local_advisory.claude_status", return_value=ProviderStatus("exhausted")),
                patch("local_advisory.subprocess.run", side_effect=execute),
            ):
                self.assertEqual(run_local(), 0)
                now = 160
                snapshot["claude"] = {"state": "exhausted", "observed_at": 110, "recovery_at": 115}
                status.write_text(json.dumps(snapshot), encoding="utf-8")
                self.assertEqual(run_local(), 1)

            self.assertEqual(calls, [[claude, "research"], [codex, "research"]])
            saved = json.loads((root / "checkpoint.json").read_text(encoding="utf-8"))["checkpoint"]
            self.assertEqual((saved["index"], saved["phase"]), (1, "blocked"))
            self.assertEqual(saved["unresolved_quota"], [["claude", 120]])

    def test_no_unneeded_stages(self):
        self.assertEqual(plan(["read"]), ())
        self.assertEqual(plan(["research", "verify"], risk=3), ("research", "verify"))
        self.assertEqual(plan(["change"], behavior_change=False), ("implement", "test"))

    def test_requirements_preserved(self):
        self.assertEqual(plan(["verify"], required=["audit2"]), ("verify", "audit1", "audit2"))
        self.assertEqual(plan(["change"], risk=3),
                         ("plan", "challenge", "implement", "test", "verify", "audit1", "audit2"))

    def test_no_cross_provider_write_or_audit(self):
        for role in ("implement", "verify", "audit1", "audit2"):
            with self.assertRaises(ValueError):
                Stage(role, ("codex", "claude"))

    def test_handoff_after_quota(self):
        calls, saved = [], []

        def execute(stage, provider):
            calls.append(provider)
            if provider == "codex":
                raise QuotaFailure(200)

        result = run_next((Stage("research", ("codex", "claude")),), Checkpoint(),
                          100, lambda _: ProviderStatus("available"), execute, saved.append)
        self.assertEqual(calls, ["codex", "claude"])
        self.assertEqual([item.phase for item in saved], ["running", "quota", "running", "done"])
        self.assertEqual(result.index, 1)

    def test_unresolved_quota_does_not_authorize_fallback_in_next_stage(self):
        providers = ("claude", "codex")
        stages = (Stage("research", providers), Stage("plan", providers))
        calls = []

        def execute(stage, provider):
            calls.append((stage.id, provider))
            if stage.id == "research" and provider == "claude":
                raise QuotaFailure()
            return 100

        def save(_):
            pass

        checkpoint = run_next(stages, Checkpoint(), 100,
                              lambda _: ProviderStatus("available", observed_at=100),
                              execute, save)
        self.assertEqual((checkpoint.index, checkpoint.phase), (1, "ready"))
        self.assertEqual(checkpoint.unresolved_quota, (("claude", 100),))
        self.assertEqual(calls, [("research", "claude"), ("research", "codex")])

        for state in ("available", "unknown", "exhausted"):
            with self.subTest(claude=state):
                calls.clear()
                result = run_next(stages, checkpoint, 500, lambda provider: ProviderStatus(
                    state if provider == "claude" else "available", observed_at=500
                ), execute, save)
                if state == "exhausted":
                    self.assertEqual(calls, [("plan", "codex")])
                    self.assertEqual(result.phase, "done")
                else:
                    self.assertEqual(calls, [])
                    self.assertEqual(result.phase, "blocked")

    def test_preread_quota_without_reset_authorizes_same_stage_fallback_after_wait(self):
        stages = (Stage("research", ("claude", "codex")),)
        calls = []

        def execute(_, provider):
            calls.append(provider)

        initial = {"claude": ProviderStatus("exhausted", observed_at=100),
                   "codex": ProviderStatus("exhausted", recovery_at=150, observed_at=100)}
        waiting = run_next(stages, Checkpoint(), 100, initial.get, execute, lambda _: None)
        self.assertEqual((waiting.phase, waiting.retry_at), ("deferred", 150))
        self.assertEqual(calls, [])

        recovered = {"claude": ProviderStatus("unknown", observed_at=150),
                     "codex": ProviderStatus("available", observed_at=150)}
        result = run_next(stages, waiting, 150, recovered.get, execute, lambda _: None)
        self.assertEqual(calls, ["codex"])
        self.assertEqual(result.phase, "done")

    def test_same_second_quota_attempt_authorizes_fallback_after_wait(self):
        stages = (Stage("research", ("codex",)), Stage("plan", ("claude", "codex")))
        calls = []

        def execute(stage, provider):
            calls.append((stage.id, provider))
            if provider == "claude":
                raise QuotaFailure(None)
            return 100 if stage.id == "research" else 500

        ready = run_next(stages, Checkpoint(), 100,
                         lambda _: ProviderStatus("available", observed_at=100),
                         execute, lambda _: None)
        self.assertEqual((ready.index, ready.stage_boundary_at), (1, 100))
        initial = {"claude": ProviderStatus("available", observed_at=100),
                   "codex": ProviderStatus("exhausted", recovery_at=500, observed_at=100)}
        waiting = run_next(stages, ready, 100, initial.get, execute, lambda _: None)
        self.assertEqual((waiting.phase, waiting.retry_at), ("deferred", 500))
        self.assertEqual(calls, [("research", "codex"), ("plan", "claude")])

        recovered = {"claude": ProviderStatus("unknown", observed_at=500),
                     "codex": ProviderStatus("available", observed_at=500)}
        result = run_next(stages, waiting, 500, recovered.get, execute, lambda _: None)
        self.assertEqual(calls, [("research", "codex"), ("plan", "claude"), ("plan", "codex")])
        self.assertEqual(result.phase, "done")

    def test_same_second_reset_observation_cannot_clear_unresolved_denial(self):
        providers = ("claude", "codex")
        stages = (Stage("research", providers), Stage("plan", providers))
        initial = {"claude": ProviderStatus("exhausted", observed_at=120),
                   "codex": ProviderStatus("available", observed_at=120)}
        ready = run_next(stages, Checkpoint(), 120, initial.get, lambda *_: 121, lambda _: None)
        self.assertEqual((ready.index, ready.unresolved_quota), (1, (("claude", 120),)))

        def status(provider):
            if provider == "claude":
                return ProviderStatus("exhausted", recovery_at=130, observed_at=120)
            return ProviderStatus("available", observed_at=125)

        result = run_next(stages, ready, 125, status,
                          lambda *_: self.fail("dispatched"), lambda _: None)
        self.assertEqual(result.unresolved_quota, (("claude", 120),))
        self.assertEqual((result.phase, result.recovery_floors), ("blocked", ()))

    def test_reset_before_denial_does_not_allow_stale_availability_in_next_stage(self):
        providers = ("claude", "codex")
        stages = (Stage("research", providers), Stage("plan", providers))
        for source in ("execute", "pre-read"):
            with self.subTest(source=source):
                calls = []

                def execute(stage, provider):
                    calls.append((stage.id, provider))
                    if stage.id == "research" and provider == "claude":
                        raise QuotaFailure(recovery_at=110, observed_at=120)
                    return 125 if stage.id == "research" else 160

                def initial(provider):
                    if provider == "claude" and source == "pre-read":
                        return ProviderStatus("exhausted", recovery_at=110, observed_at=120)
                    return ProviderStatus("available", observed_at=120)

                ready = run_next(stages, Checkpoint(), 120, initial, execute, lambda _: None)
                result = run_next(stages, ready, 160,
                                  lambda _: ProviderStatus("available", observed_at=115),
                                  execute, lambda _: None)
                expected = [("research", "claude")] if source == "execute" else []
                self.assertEqual(calls, expected + [("research", "codex")])
                self.assertEqual((result.index, result.phase), (1, "blocked"))
                self.assertEqual(result.unresolved_quota, (("claude", 120),))
                self.assertEqual(result.recovery_floors, ())

    def test_repeated_quota_without_reset_does_not_authorize_next_stage_fallback(self):
        providers = ("claude", "codex")
        stages = (Stage("research", providers), Stage("plan", providers))
        calls = []
        denial = ProviderStatus("exhausted", observed_at=100)

        for completion, boundary in ((100, 100), (None, None), (99, None), (True, None)):
            with self.subTest(completion=completion):
                calls.clear()

                def execute(stage, provider):
                    calls.append((stage.id, provider))
                    return completion

                def status(provider):
                    return denial if provider == "claude" else ProviderStatus("available", observed_at=100)

                checkpoint = run_next(stages, Checkpoint(), 100, status, execute, lambda _: None)
                self.assertEqual((checkpoint.phase, checkpoint.stage_boundary_at), ("ready", boundary))
                result = run_next(stages, checkpoint, 101, status, execute, lambda _: None)
                self.assertEqual(result.phase, "blocked")
                self.assertEqual(calls, [("research", "codex")])

    def test_unknown_is_not_exhausted(self):
        def status(provider):
            return ProviderStatus("unknown" if provider == "codex" else "available")

        result = run_next((Stage("research", ("codex", "claude")),), Checkpoint(),
                          100, status, lambda *_: self.fail("dispatched"), lambda _: None)
        self.assertEqual(result.phase, "blocked")

    def test_recovery_requires_time_and_availability(self):
        stages = (Stage("plan", ("claude", "codex")),)
        attempt = []
        execute = lambda _, provider: attempt.append(provider)
        save = lambda _: None
        exhausted = lambda _: ProviderStatus("exhausted", 200)
        cp = run_next(stages, Checkpoint(), 100, exhausted, execute, save)
        self.assertEqual(cp.phase, "deferred")
        self.assertEqual(run_next(stages, cp, 199, exhausted, execute, save), cp)
        self.assertEqual(attempt, [])
        self.assertEqual(run_next(stages, cp, 200, lambda _: ProviderStatus("unknown"),
                                  execute, save), cp)
        self.assertEqual(attempt, [])
        self.assertEqual(run_next(stages, cp, 200, lambda _: ProviderStatus("available", observed_at=200),
                                  execute, save).phase, "done")
        self.assertEqual(attempt, ["claude"])

    def test_crash_or_nonquota_failure_blocks(self):
        stages = (Stage("plan", ("claude", "codex")),)
        calls = []

        def execute(_, provider):
            calls.append(provider)
            raise RuntimeError("unknown outcome")

        status = lambda _: ProviderStatus("available")
        save = lambda _: None
        self.assertEqual(run_next(stages, Checkpoint(phase="running"), 100, status,
                                  execute, save).phase, "blocked")
        self.assertEqual(calls, [])
        self.assertEqual(run_next(stages, Checkpoint(), 100, status,
                                  execute, save).phase, "blocked")
        self.assertEqual(calls, ["claude"])

    def test_fresh_quota_after_recovery_agrees_with_durable_state(self):
        stages = (Stage("plan", ("claude",)),)
        saved = []

        def execute(*_):
            raise QuotaFailure()

        result = run_next(stages, Checkpoint(phase="deferred", retry_at=200,
                                            recovery_floors=(("claude", 200),)), 201,
                          lambda _: ProviderStatus("available", observed_at=201),
                          execute, saved.append)
        self.assertEqual(result.phase, "blocked")
        self.assertEqual(result, saved[-1])

    def test_recovery_respects_each_provider_reset(self):
        stages = (Stage("research", ("codex", "claude")), Stage("plan", ("codex", "claude")))
        saved, calls = [], []
        cp = run_next(stages, Checkpoint(), 100,
                      lambda p: ProviderStatus("exhausted", 300 if p == "codex" else 200),
                      lambda *_: self.fail("dispatched while exhausted"), saved.append)
        self.assertEqual(cp.retry_at, 200)
        result = run_next(stages, cp, 201,
                          lambda _: ProviderStatus("available", observed_at=201),
                          lambda _, provider: calls.append(provider), saved.append)
        self.assertEqual(result.phase, "ready")
        self.assertEqual(calls, ["claude"])
        done = run_next(stages, result, 202,
                        lambda _: ProviderStatus("available", observed_at=201),
                        lambda _, provider: calls.append(provider), saved.append)
        self.assertEqual(done.phase, "done")
        self.assertEqual(calls, ["claude", "claude"])

    def test_unknown_primary_after_reset_does_not_trigger_fallback(self):
        stages = (Stage("research", ("codex", "claude")),)
        cp = Checkpoint(phase="deferred", retry_at=200,
                        recovery_floors=(("claude", 200), ("codex", 200)))
        def status(provider):
            return ProviderStatus("unknown" if provider == "codex" else "available",
                                  observed_at=201)
        self.assertEqual(run_next(stages, cp, 201, status,
                                  lambda *_: self.fail("dispatched"), lambda _: None), cp)
        def stale(provider):
            return (ProviderStatus("exhausted", recovery_at=200, observed_at=100)
                    if provider == "codex" else ProviderStatus("available", observed_at=201))
        self.assertEqual(run_next(stages, cp, 201, stale,
                                  lambda *_: self.fail("dispatched"), lambda _: None), cp)
        def stale_missing_reset(provider):
            return (ProviderStatus("exhausted", observed_at=150)
                    if provider == "codex" else ProviderStatus("available", observed_at=201))
        self.assertEqual(run_next(stages, cp, 201, stale_missing_reset,
                                  lambda *_: self.fail("dispatched"), lambda _: None), cp)

    def test_omitted_reset_does_not_replace_known_active_window(self):
        stages = (Stage("research", ("codex",)),)
        cp = Checkpoint(phase="deferred", retry_at=200, recovery_floors=(("codex", 200),))
        cp = run_next(stages, cp, 110, lambda _: ProviderStatus("exhausted", observed_at=110),
                      lambda *_: self.fail("dispatched"), lambda _: None)
        self.assertEqual(cp.unresolved_quota, ())
        self.assertEqual(run_next(stages, cp, 200,
                                  lambda _: ProviderStatus("available", observed_at=200),
                                  lambda *_: None, lambda _: None).phase, "done")

    def test_wait_reschedules_past_stale_reset_but_accepts_earlier_fresh_availability(self):
        stages = (Stage("research", ("codex", "claude")),)
        cp = Checkpoint(phase="deferred", retry_at=200,
                        recovery_floors=(("claude", 350), ("codex", 200)))

        def waiting(provider):
            return ProviderStatus("exhausted", 200 if provider == "codex" else 350, 100)

        save = lambda _: None
        after = run_next(stages, cp, 200, waiting, lambda *_: self.fail("dispatched"), save)
        # The caller rechecks the just-passed confirmed floor before waiting for a later one.
        self.assertEqual(after.retry_at, 200)
        self.assertEqual(run_next(stages, after, 201,
                                  lambda _: ProviderStatus("available", observed_at=201),
                                  lambda _, p: self.assertEqual(p, "codex"), save).phase, "done")

    def test_wait_reschedules_when_all_providers_have_new_future_resets(self):
        stages = (Stage("research", ("codex", "claude")),)
        cp = Checkpoint(phase="deferred", retry_at=200,
                        recovery_floors=(("claude", 300), ("codex", 200)))
        def status(provider):
            return ProviderStatus("exhausted", 400 if provider == "codex" else 350, 201)
        result = run_next(stages, cp, 201, status, lambda *_: self.fail("dispatched"), lambda _: None)
        self.assertEqual(result.retry_at, 350)

    def test_waiting_provider_does_not_block_newly_observed_other_provider(self):
        stages = (Stage("research", ("codex", "claude")),)
        for waiting in stages[0].providers:
            with self.subTest(waiting=waiting):
                other = next(p for p in stages[0].providers if p != waiting)
                cp = run_next(stages, Checkpoint(), 100, lambda p:
                              ProviderStatus("exhausted", 300, 100) if p == waiting
                              else ProviderStatus("unknown"),
                              lambda *_: self.fail("dispatched"), lambda _: None)
                calls = []
                result = run_next(stages, cp, 101, lambda p:
                                  ProviderStatus("exhausted", 300, 100) if p == waiting
                                  else ProviderStatus("available", observed_at=101),
                                  lambda _, p: calls.append(p), lambda _: None)
                self.assertEqual(result.phase, "done")
                self.assertEqual(calls, [other])
