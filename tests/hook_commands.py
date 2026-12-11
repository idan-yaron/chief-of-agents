"""Runs the plugin's hook commands from hooks.json the way Claude Code does: through a shell, with CLAUDE_PLUGIN_ROOT set
and the event JSON on stdin. Each command runs under every shell found (zsh, bash, sh; Git Bash on Windows) in three
setups: only `python3` on PATH (a fresh Mac), only `python` (a typical Windows install), and no Python at all.

Usage: python tests/hook_commands.py [interpreter]   (default: the interpreter running this script)
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1] / "plugin"
HOOKS = json.loads((PLUGIN / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
INTERPRETER = sys.argv[1] if len(sys.argv) > 1 else sys.executable
WINDOWS = os.name == "nt"
LIMIT_S = 5.0


def shells() -> list:
    found = []
    for name in ("zsh", "bash", "sh"):
        path = shutil.which(name)
        if not path:
            continue
        # On Windows only Git Bash runs hooks; System32\bash.exe is WSL.
        if WINDOWS and "git" not in path.lower():
            continue
        found.append((name, path))
    if not found:
        sys.exit("no POSIX shell found")
    return found


def shim_dir(root: Path, works: set) -> Path:
    """A PATH folder where each of python and python3 either runs the interpreter or is missing (exit 127)."""
    d = root / ("-".join(sorted(works)) or "none")
    d.mkdir()
    for name in ("python", "python3"):
        body = f'exec "{Path(INTERPRETER).as_posix()}" "$@"' if name in works else 'echo "{0}: command not found" >&2; exit 127'.format(name)
        p = d / name
        with open(p, "w", encoding="utf-8", newline="\n") as f:  # Path.write_text(newline=) needs Python 3.10
            f.write("#!/bin/sh\n" + body + "\n")
        p.chmod(0o755)
    return d


def run(shell: str, command: str, path_dir: Path, event: dict):
    env = dict(os.environ, CLAUDE_PLUGIN_ROOT=str(PLUGIN))
    # The shim folder first; the system folders stay for the shell itself, and the shims shadow any python there.
    env["PATH"] = os.pathsep.join([str(path_dir), env.get("PATH", "")]) if WINDOWS else f"{path_dir}:/usr/bin:/bin"
    t0 = time.perf_counter()
    p = subprocess.run([shell, "-c", command], input=json.dumps(event), capture_output=True, text=True, env=env,
                       encoding="utf-8", timeout=30)
    return p, time.perf_counter() - t0


def main() -> None:
    session = [h["command"] for group in HOOKS["SessionStart"] for h in group["hooks"]]
    guard = [h["command"] for group in HOOKS["PreToolUse"] for h in group["hooks"]]
    assert len(session) == 1 and len(guard) == 1, "hooks.json changed shape; update this test"
    start = {"hook_event_name": "SessionStart", "source": "startup"}
    push = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "git push origin main"}}
    status = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "git status"}}
    failures, slowest = [], 0.0

    def check(label, ok, p):
        if not ok:
            failures.append(f"{label}: exit {p.returncode}, stdout {p.stdout[:200]!r}, stderr {p.stderr[:200]!r}")

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        setups = {"python3 only": shim_dir(root, {"python3"}), "python only": shim_dir(root, {"python"}),
                  "no python": shim_dir(root, set())}
        for shell_name, shell in shells():
            for setup, d in setups.items():
                label = f"{shell_name}, {setup}"
                outs = []
                for i, command in enumerate(session):
                    p, t = run(shell, command, d, start)
                    slowest = max(slowest, t)
                    outs.append(p)
                    if setup == "no python":
                        continue
                    ctx = json.loads(p.stdout)["hookSpecificOutput"]["additionalContext"] if p.stdout.strip() else ""
                    check(f"{label}, SessionStart {i + 1}", p.returncode == 0 and ctx.startswith("# Chief of Agents"), p)
                p, t = run(shell, guard[0], d, push)
                slowest = max(slowest, t)
                if setup == "no python":
                    check(f"{label}, no-Python notice", "guard is off" in outs[0].stdout, outs[0])
                    check(f"{label}, guard fails open without Python", p.returncode != 0 and not p.stdout.strip(), p)
                    continue
                out = json.loads(p.stdout) if p.stdout.strip() else {}
                decision = out.get("hookSpecificOutput", {}).get("permissionDecision")
                check(f"{label}, guard asks on git push", p.returncode == 0 and decision == "ask", p)
                p, t = run(shell, guard[0], d, status)
                slowest = max(slowest, t)
                check(f"{label}, guard passes git status", p.returncode == 0 and not p.stdout.strip(), p)
            print(f"{shell_name} ({shell}): 3 setups checked")

    version = subprocess.run([INTERPRETER, "--version"], capture_output=True, text=True).stdout.strip()
    print(f"interpreter {INTERPRETER} ({version}); slowest hook {slowest:.2f} s")
    if slowest > LIMIT_S:
        failures.append(f"slowest hook took {slowest:.2f} s, over {LIMIT_S} s")
    if failures:
        print("\n".join(failures))
        sys.exit(1)
    print("hook commands ok")


if __name__ == "__main__":
    main()
