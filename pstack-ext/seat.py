#!/usr/bin/env python3
"""Run one pstack panel seat on a non-Claude model through its local CLI.

Used by ~/.claude/rules/pstack-external.md. Binaries and logins are the ones
T3 Code installed under ~/.t3; nothing here stores credentials.

    seat.py gpt    --model gpt-6.2-astra   --effort max  --cwd DIR --brief FILE --out FILE [--write]
    seat.py gemini --model gemini-4-carbon --effort high --cwd DIR --brief FILE --out FILE

Exit codes: 0 ok, 2 usage or isolation guard, 4 CLI not found, 5 the CLI
failed (auth, quota, bad model), 6 timeout, 7 the seat made commits whose
message lacks the 验证/回滚 lines (--out is still written).

Inside Orca (ORCA_CLI_COMMAND set) with orca.json "enabled", the CLI runs in a
visible Orca terminal tab instead; this process still waits for it, so --out,
exit codes and the caller's wait hook stay the same. Outside Orca nothing changes.
"""
import argparse
import json
import os
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

T3_TOOLS = Path.home() / ".t3" / "tools"
ORCA_CONFIG = Path(__file__).resolve().with_name("orca.json")
KEEP_TERMINAL = ("always", "on_failure", "never")

EXIT_USAGE, EXIT_NO_CLI, EXIT_FAILED, EXIT_TIMEOUT, EXIT_COMMIT_MESSAGE = 2, 4, 5, 6, 7
# The same check Claude Code's PreToolUse hook and the cloud commit-msg hook run;
# a CLI seat commits outside both, so seat.py runs it on what the seat committed.
COMMIT_CHECK = Path(__file__).resolve().parent.parent / "hooks" / "require-commit-verify-rollback.py"

# Set when this process is the copy running inside an Orca terminal: its result
# goes to this file for the waiting outer process.
inner_status = None


def write_status(code, report):
    tmp = inner_status.with_name(inner_status.name + ".tmp")
    tmp.write_text(json.dumps({"code": code, "report": report}, ensure_ascii=False))
    tmp.replace(inner_status)


def die(code, message):
    print(f"seat.py: {message}", file=sys.stderr)
    if inner_status:
        write_status(code, f"seat.py: {message}")
    sys.exit(code)


def codex_bin():
    active = T3_TOOLS / "codex" / "active.json"
    if active.is_file():
        version = json.loads(active.read_text())["version"]
        candidate = T3_TOOLS / "codex" / version / "bin" / "codex"
        if candidate.is_file():
            return str(candidate)
    return shutil.which("codex")


def antigravity_bin():
    root = T3_TOOLS / "antigravity-acp" / "darwin-arm64"
    active = root / "active.json"
    if active.is_file():
        release = json.loads(active.read_text())["releaseId"]
        candidate = root / "versions" / release / "antigravity"
        if candidate.is_file():
            return str(candidate)
    return shutil.which("agy") or shutil.which("antigravity")


# Inherited from a git hook or a wrapper, these would make git describe some
# other repository than the one --cwd is in.
GIT_LOCATION_VARS = (
    "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE",
    "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE", "GIT_PREFIX",
)


def git(cwd, *args):
    env = {k: v for k, v in os.environ.items() if k not in GIT_LOCATION_VARS}
    return subprocess.run(
        ["git", "-C", str(cwd), *args],
        capture_output=True, text=True, env={**env, "LC_ALL": "C"},
    )


def head(cwd):
    result = git(cwd, "rev-parse", "--verify", "-q", "HEAD")
    return result.stdout.strip() if result.returncode == 0 else None


def unlabeled_commits(cwd, before):
    """Subjects of commits made since `before` that COMMIT_CHECK refuses."""
    after = head(cwd)
    if after is None or after == before:
        return []
    shas = git(cwd, "rev-list", after, *([f"^{before}"] if before else [])).stdout.split()
    refused = []
    with tempfile.TemporaryDirectory() as tmp:
        message_file = Path(tmp) / "msg"
        for sha in shas:
            message = git(cwd, "log", "-1", "--format=%B", sha).stdout
            message_file.write_text(message)
            check = subprocess.run([sys.executable, str(COMMIT_CHECK), str(message_file)], capture_output=True)
            if check.returncode != 0:
                refused.append(f"{sha[:10]} {message.strip().splitlines()[0] if message.strip() else '(empty)'}")
    return refused


MAX_SCAN = 20000


def holds_a_repo(cwd):
    """True when cwd, an ancestor, or anything beneath it has a .git entry."""
    if any((d / ".git").exists() for d in (cwd, *cwd.parents)):
        return True
    seen = 0
    for _, dirs, files in os.walk(cwd):
        if ".git" in dirs or ".git" in files:
            return True
        seen += len(dirs) + len(files)
        if seen > MAX_SCAN:
            return True
    return False


def isolation_problem(cwd):
    """Why a seat that can write must not run in cwd, or None when it may.

    Allowed: a linked git worktree, or a directory with no repo in, above or
    beneath it. Anything git cannot answer cleanly is refused.
    """
    git_dir = git(cwd, "rev-parse", "--path-format=absolute", "--git-dir")
    if git_dir.returncode == 0:
        common = git(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir")
        if common.returncode != 0 or not git_dir.stdout.strip() or not common.stdout.strip():
            return f"git could not describe {cwd}: {common.stderr.strip()}"
        if git_dir.stdout.strip() == common.stdout.strip():
            return f"{cwd} is a repo's primary checkout"
        return None
    if "not a git repository" not in git_dir.stderr:
        return f"git could not describe {cwd}: {git_dir.stderr.strip()}"
    if holds_a_repo(cwd):
        return f"{cwd} is not a worktree but has a git repo in, above or beneath it (or is too large to scan)"
    return None


def kill_group(proc):
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(proc.pid, sig)
        except (ProcessLookupError, PermissionError):
            # macOS answers EPERM when only zombies are left in the group.
            return
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass


def run(cmd, cwd, stdin_text, timeout, show_progress=False):
    # The CLI gets its own process group so that a timeout, or seat.py itself
    # being interrupted, stops the shells and tools it spawned along with it.
    # show_progress: in an Orca tab, also echo the CLI's stderr to the screen.
    proc = subprocess.Popen(
        cmd,
        cwd=cwd,
        stdin=subprocess.PIPE if stdin_text is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    try:
        if show_progress:
            stdout, stderr = communicate_echoing_stderr(proc, stdin_text, timeout)
        else:
            stdout, stderr = proc.communicate(stdin_text, timeout=timeout)
    except subprocess.TimeoutExpired:
        kill_group(proc)
        die(EXIT_TIMEOUT, f"timed out after {timeout}s: {cmd[0]}")
    except BaseException:
        kill_group(proc)
        raise
    return subprocess.CompletedProcess(cmd, proc.returncode, stdout, stderr)


def communicate_echoing_stderr(proc, stdin_text, timeout):
    """Like communicate(), but stderr lines also reach this terminal as they arrive."""
    out, err = [], []

    def pump_stdout():
        out.append(proc.stdout.read())

    def pump_stderr():
        for line in proc.stderr:
            err.append(line)
            sys.stderr.write(line)
            sys.stderr.flush()

    readers = [threading.Thread(target=pump_stdout, daemon=True), threading.Thread(target=pump_stderr, daemon=True)]
    for reader in readers:
        reader.start()
    if stdin_text is not None:
        try:
            proc.stdin.write(stdin_text)
        except BrokenPipeError:
            pass
        proc.stdin.close()
    proc.wait(timeout=timeout)
    for reader in readers:
        reader.join(timeout=5)
    return "".join(out), "".join(err)


def run_gpt(args, brief):
    binary = codex_bin() or die(EXIT_NO_CLI, "codex CLI not found under ~/.t3/tools or on PATH")
    # --ignore-user-config: ~/.codex/config.toml sets max effort, a notify hook,
    # MCP servers and plugins; a panel seat wants none of them. Auth still loads.
    cmd = [
        binary, "exec", "--ignore-user-config", "--ephemeral",
        "-m", args.model,
        "-c", f"model_reasoning_effort={args.effort}",
        "-s", "workspace-write" if args.write else "read-only",
        "--skip-git-repo-check",
        "-C", str(args.cwd),
        "-o", str(args.out),
        "-",
    ]
    result = run(cmd, args.cwd, brief, args.timeout, show_progress=inner_status is not None)
    if result.returncode != 0 or not args.out.is_file() or not args.out.read_text().strip():
        tail = "\n".join((result.stderr or result.stdout).strip().splitlines()[-5:])
        die(EXIT_FAILED, f"codex exit {result.returncode}\n{tail}")


def run_gemini(args, brief):
    binary = antigravity_bin() or die(EXIT_NO_CLI, "antigravity CLI not found under ~/.t3/tools or on PATH")
    cmd = [
        binary, "-p", brief,
        "--model", f"{args.model}-{args.effort}",
        "--sandbox",
        "--output-format", "json",
        "--print-timeout", f"{args.timeout}s",
    ]
    result = run(cmd, args.cwd, None, args.timeout + 30)
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        tail = "\n".join((result.stderr or result.stdout).strip().splitlines()[-5:])
        die(EXIT_FAILED, f"antigravity exit {result.returncode}, no JSON result\n{tail}")
    response = (payload.get("response") or "").strip()
    if result.returncode != 0 or payload.get("status") != "SUCCESS" or not response:
        die(EXIT_FAILED, f"antigravity exit {result.returncode}, status {payload.get('status')}: {str(payload)[:400]}")
    args.out.write_text(response + "\n")


def orca_settings():
    """The orca.json settings when this run should use an Orca tab, else None."""
    if not os.environ.get("ORCA_CLI_COMMAND") or not ORCA_CONFIG.is_file():
        return None
    try:
        settings = json.loads(ORCA_CONFIG.read_text())
    except ValueError as error:
        print(f"seat.py: ignoring {ORCA_CONFIG}: {error}", file=sys.stderr)
        return None
    if not settings.get("enabled"):
        return None
    if settings.get("keep_terminal", "on_failure") not in KEEP_TERMINAL:
        print(f"seat.py: ignoring {ORCA_CONFIG}: keep_terminal must be one of {KEEP_TERMINAL}", file=sys.stderr)
        return None
    return settings


def orca(*args):
    result = subprocess.run(
        [os.environ["ORCA_CLI_COMMAND"], *args, "--json"], capture_output=True, text=True, timeout=60
    )
    try:
        payload = json.loads(result.stdout)
    except ValueError:
        payload = {}
    if result.returncode != 0 or not payload.get("ok"):
        raise RuntimeError((result.stderr or result.stdout).strip()[:400])
    return payload["result"]


def run_in_orca_tab(args, settings):
    """Run this same seat inside a visible Orca terminal and relay its result.

    Returns False when Orca could not take it (the caller then runs it here).
    """
    status = args.out.with_name(args.out.name + ".orca-status.json")
    status.unlink(missing_ok=True)
    # Absolute paths: the tab's shell starts in Orca's workspace, not the caller's cwd.
    inner = [
        sys.executable, str(Path(__file__).resolve()), args.vendor,
        "--model", args.model, "--effort", args.effort,
        "--cwd", str(args.cwd), "--brief", str(args.brief), "--out", str(args.out),
        "--timeout", str(args.timeout), *(["--write"] if args.write else []),
        "--orca-inner", str(status),
    ]
    keep = settings.get("keep_terminal", "on_failure")
    tail = {"always": "", "on_failure": "; [ $? -eq 0 ] && exit", "never": "; exit"}[keep]
    try:
        terminal = orca(
            "terminal", "create", "--title", f"seat {args.vendor} {args.model} {args.effort}",
            "--command", shlex.join(inner) + tail,
        )["terminal"]
    except (RuntimeError, OSError, subprocess.TimeoutExpired, KeyError) as error:
        print(f"seat.py: Orca tab unavailable, running here: {error}", file=sys.stderr)
        return False

    handle = terminal.get("handle")

    def close_tab():
        if handle:
            try:
                orca("terminal", "close", "--terminal", handle)
            except (RuntimeError, OSError, subprocess.TimeoutExpired):
                pass

    def stop(signum, _frame):
        close_tab()
        sys.exit(128 + signum)

    for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(sig, stop)

    # The inner copy enforces --timeout itself; this only catches a tab that died silently.
    deadline = time.monotonic() + args.timeout + 120
    while not status.is_file():
        if time.monotonic() > deadline:
            close_tab()
            die(EXIT_TIMEOUT, f"Orca tab {handle} gave no result within {args.timeout + 120}s")
        time.sleep(2)
    result = json.loads(status.read_text())
    status.unlink(missing_ok=True)
    print(result["report"], file=sys.stdout if result["code"] == 0 else sys.stderr)
    sys.exit(result["code"])


def main():
    global inner_status
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("vendor", choices=["gpt", "gemini"])
    parser.add_argument("--model", required=True)
    parser.add_argument("--effort", required=True)
    parser.add_argument("--cwd", required=True, type=Path)
    parser.add_argument("--brief", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--write", action="store_true", help="gpt only: let the seat edit files and run commands in --cwd")
    parser.add_argument("--timeout", type=int, default=1500, help="seconds (default 1500)")
    parser.add_argument("--orca-inner", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    inner_status = args.orca_inner

    args.cwd, args.brief, args.out = args.cwd.resolve(), args.brief.resolve(), args.out.resolve()
    if not args.cwd.is_dir():
        die(EXIT_USAGE, f"--cwd is not a directory: {args.cwd}")
    if not args.brief.is_file() or not args.brief.read_text().strip():
        die(EXIT_USAGE, f"--brief is missing or empty: {args.brief}")
    if args.write and args.vendor == "gemini":
        die(EXIT_USAGE, "--write is gpt only; a gemini seat can always write, so isolation is enforced instead")

    if not args.out.parent.is_dir():
        die(EXIT_USAGE, f"--out parent directory does not exist: {args.out.parent}")
    if args.out.is_dir():
        die(EXIT_USAGE, f"--out is a directory: {args.out}")
    if args.out == args.brief:
        die(EXIT_USAGE, f"--out and --brief are the same file: {args.out}")
    if not os.access(args.out.parent, os.W_OK):
        die(EXIT_USAGE, f"--out parent directory is not writable: {args.out.parent}")

    # A gemini seat cannot be made read-only (2026-11-19: with --sandbox it still
    # created a file), and a gpt --write seat edits by design.
    if args.vendor == "gemini" or args.write:
        problem = isolation_problem(args.cwd)
        if problem:
            die(EXIT_USAGE, f"{problem}; give this seat its own git worktree, or a copy without .git outside any repo")
        if not COMMIT_CHECK.is_file():
            die(EXIT_USAGE, f"commit message check not found: {COMMIT_CHECK}")

    brief = args.brief.read_text()
    try:
        args.out.unlink(missing_ok=True)
    except OSError as error:
        die(EXIT_USAGE, f"cannot replace --out: {error}")

    if not inner_status:
        settings = orca_settings()
        if settings:
            run_in_orca_tab(args, settings)  # returns only when Orca could not take it
    else:
        print(f"seat {args.vendor} {args.model} {args.effort} in {args.cwd}\nbrief: {args.brief}\nout:   {args.out}\n", flush=True)

    # A caller that stops seat.py (a Bash time limit, a closed terminal) must
    # not leave the CLI running; SIGINT already raises KeyboardInterrupt.
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, lambda signum, _frame: sys.exit(128 + signum))
    before = head(args.cwd)
    (run_gpt if args.vendor == "gpt" else run_gemini)(args, brief)

    report = [f"ok {args.vendor} {args.model} {args.effort} -> {args.out} ({args.out.stat().st_size} bytes)"]
    status = git(args.cwd, "status", "--short")
    if status.returncode == 0:
        changed = status.stdout.strip()
        report.append(f"git status in {args.cwd}:\n{changed}" if changed else f"git status in {args.cwd}: clean")
    refused = unlabeled_commits(args.cwd, before) if args.vendor == "gemini" or args.write else []
    if refused:
        die(EXIT_COMMIT_MESSAGE, "\n".join([
            *report,
            "these seat commits lack the 验证/回滚 lines; reword them before merging:",
            *refused,
        ]))
    print("\n".join(report))
    if inner_status:
        write_status(0, "\n".join(report))


if __name__ == "__main__":
    try:
        main()
    except BaseException as error:
        # An inner copy that ends any other way (tab closed, crash) must still
        # answer, or the outer process waits out the whole timeout.
        if inner_status and not inner_status.exists():
            code = error.code if isinstance(error, SystemExit) and isinstance(error.code, int) else EXIT_FAILED
            write_status(code or EXIT_FAILED, f"seat.py: the Orca tab stopped early: {error!r}")
        raise
