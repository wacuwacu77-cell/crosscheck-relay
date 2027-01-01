"""Opt-in smoke test: synthetic limit signal, real read-only CLI callback."""

import argparse
import subprocess
from time import time

from handoff_runner import Checkpoint, ProviderStatus, Stage, run_next

TOKEN = "CROSSCHECK_RELAY_SMOKE_OK"
PROMPT = "Return only CROSSCHECK_RELAY_SMOKE_OK. Synthetic check. Do not use tools."
COMMANDS = {
    "claude": ["claude.cmd", "-p", "--model", "sonnet", "--effort", "low",
               "--tools", "", "--strict-mcp-config", "--no-session-persistence",
               "--settings", '{"disableAllHooks":true}', PROMPT],
    "copilot": ["copilot.cmd", "-p", PROMPT, "--model", "auto", "--silent",
                "--no-custom-instructions", "--no-ask-user", "--available-tools=",
                "--no-remote-export", "--no-auto-update"],
    "codex": ["codex.exe", "-a", "never", "exec", "--sandbox", "read-only",
              "--ephemeral", "--skip-git-repo-check", "--model", "gpt-6.2-sol",
              "-c", 'model_reasoning_effort="low"', PROMPT],
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from", dest="source", choices=COMMANDS, required=True)
    parser.add_argument("--to", dest="target", choices=COMMANDS, required=True)
    args = parser.parse_args()
    if args.source == args.target:
        parser.error("Choose different providers")

    def status(provider):
        return ProviderStatus("exhausted" if provider == args.source else "available")

    def execute(_, provider):
        # Fixed arguments only. Synthetic prompt has no workspace or customer data.
        result = subprocess.run(COMMANDS[provider], capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=120)
        if result.returncode:
            raise RuntimeError(f"CLI exited {result.returncode}")
        if not any(line.strip() == TOKEN for line in result.stdout.splitlines()):
            raise RuntimeError("Expected smoke response not found")

    state = run_next((Stage("research", (args.source, args.target)),), Checkpoint(),
                     int(time()), status, execute,
                     lambda cp: print(cp.phase, cp.provider, cp.detail, flush=True))
    if state.phase != "done":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
