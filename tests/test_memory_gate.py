#!/usr/bin/env python3
"""验证记忆护栏。跑法：python3 tests/test_memory_gate.py"""
import importlib.util
import json
import os
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOOK = ROOT / "hooks" / "memory-gate.py"
failed = 0


def report(ok, label):
    global failed
    failed += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {label}")


def run(home, payload):
    env = {**os.environ, "HOME": str(home)}
    return subprocess.run(
        ["/usr/bin/python3", str(HOOK)], input=json.dumps(payload), text=True, capture_output=True, env=env
    )


def prompt(home, text, session="s1"):
    run(home, {"hook_event_name": "UserPromptSubmit", "session_id": session, "prompt": text})


def tool(home, event, name, tool_input, session="s1"):
    return run(home, {"hook_event_name": event, "session_id": session, "cwd": "/x", "tool_name": name, "tool_input": tool_input})


def body(n):
    """n 行、带依据行的记忆内容。"""
    return "依据：推断，测试\n" + "".join(f"line {i}\n" for i in range(n - 1))


def detection_cases(home):
    os.environ["HOME"] = str(home)
    spec = importlib.util.spec_from_file_location("gate", HOOK)
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    mem = home / ".claude/projects/-Users-l-shift/memory"
    cases = [
        (True, "Write", {"file_path": str(mem / "feedback.md")}),
        (True, "Edit", {"file_path": str(mem / "MEMORY.md")}),
        (True, "Write", {"file_path": "~/.claude/projects/-Users-l-shift/memory/x.md"}),
        (False, "Write", {"file_path": str(home / ".claude/projects/-Users-l-shift/abc.jsonl")}),
        (False, "Write", {"file_path": "/tmp/memory/x.md"}),
        (False, "Edit", {"file_path": str(home / "repo/CLAUDE.md")}),
        (True, "Bash", {"command": f"echo hi > {mem}/a.md"}),
        (True, "Bash", {"command": "sed -i '' 's/a/b/' ~/.claude/projects/p/memory/a.md"}),
        (True, "Bash", {"command": f"rm {mem}/a.md"}),
        (True, "Bash", {"command": f"cat > {mem}/a.md <<'EOF'\nx\nEOF"}),
        (True, "Bash", {"command": f"git -C {home}/.claude/projects checkout -- p/memory"}),
        (True, "Bash", {"command": "cd ~/.claude/projects && rm p/memory/a.md"}),
        (False, "Bash", {"command": f"cat {mem}/MEMORY.md"}),
        (False, "Bash", {"command": f"ls {mem} 2>/dev/null"}),
        (False, "Bash", {"command": "grep -r port ~/.claude/projects/*/memory/ 2>&1 | head"}),
        (False, "Bash", {"command": f"git -C {home}/.claude/projects log --oneline -- p/memory"}),
        (False, "Bash", {"command": "echo hi > /tmp/a.txt"}),
        (False, "Bash", {"command": f"for t in tests/*.py; do python3 \"$t\"; done; ls {mem} 2>&1 | head -3"}),
        (True, "Bash", {"command": f"python3 - <<'EOF'\nopen('{mem}/a.md', 'w').write('x')\nEOF"}),
        (True, "Bash", {"command": f"echo x | tee {mem}/a.md"}),
        (False, "Bash", {"command": "git commit -F - <<'EOF'\nmemory-gate: 改动进 ~/.claude/projects 的仓库\nEOF"}),
        (False, "Bash", {"command": "python3 - <<'EOF'\ns = 'r\"\\.claude/projects\\b.*\\bmemory\\b\"'\nEOF"}),
        (False, "Read", {"file_path": str(mem / "a.md")}),
    ]
    for expected, name, tool_input in cases:
        got = gate.touches_memory({"tool_name": name, "tool_input": tool_input})
        label = tool_input.get("command") or tool_input.get("file_path")
        report(got == expected, f"{'算' if expected else '不算'}改记忆: {name} {label!r}")


def no_approval_cases(home):
    mem = home / ".claude/projects/p/memory"
    prompt(home, "帮我修一下登录页")
    report(tool(home, "PreToolUse", "Write", {"file_path": str(mem / "a.md"), "content": body(5)}).returncode == 0, "不用用户批准就能写")
    report(tool(home, "PreToolUse", "Bash", {"command": f"rm {mem}/a.md"}).returncode == 0, "Bash 删记忆不用批准")


def provenance_cases(home):
    mem = home / ".claude/projects/p/memory"
    missing = tool(home, "PreToolUse", "Write", {"file_path": str(mem / "a.md"), "content": "---\nname: a\n---\nx\n"})
    report(missing.returncode == 2 and "依据" in missing.stderr, "新记忆没有依据行拦下")
    for line in ["依据：用户原话「只合本地 main」", "**依据**: 推断，看到两次", "  依据:推断"]:
        result = tool(home, "PreToolUse", "Write", {"file_path": str(mem / "a.md"), "content": f"x\n{line}\n"})
        report(result.returncode == 0, f"依据行写法 {line!r} 放行")
    report(tool(home, "PreToolUse", "Write", {"file_path": str(mem / "MEMORY.md"), "content": "- [a](a.md)\n"}).returncode == 0, "MEMORY.md 不要依据行")
    (mem / "old.md").write_text("旧条目\n没有依据\n")
    edit = tool(home, "PreToolUse", "Edit", {"file_path": str(mem / "old.md"), "old_string": "旧条目", "new_string": "旧条目改"})
    report(edit.returncode == 0, "Edit 旧条目不补依据也放行")


def cap_cases(home):
    mem = home / ".claude/projects/cap/memory"
    mem.mkdir(parents=True)

    def pre(name, tool_input):
        return tool(home, "PreToolUse", name, tool_input, session="c1")

    report(pre("Write", {"file_path": str(mem / "a.md"), "content": body(25)}).returncode == 0, "单条 25 行放行")
    long = pre("Write", {"file_path": str(mem / "a.md"), "content": body(26)})
    report(long.returncode == 2 and "单条上限" in long.stderr, "单条 26 行拦下")

    for i in range(15):
        (mem / f"e{i}.md").write_text(body(5))
    (mem / "MEMORY.md").write_text(body(15))
    report(pre("Write", {"file_path": str(mem / "e0.md"), "content": body(6)}).returncode == 0, "15 条时改已有条目放行")
    extra = pre("Write", {"file_path": str(mem / "new.md"), "content": body(3)})
    report(extra.returncode == 2 and "条目 16 条" in extra.stderr, "第 16 条拦下（MEMORY.md 不算条目）")
    report("记忆变化" in extra.stderr, "超限提示里让模型把删了什么写进汇报")

    for i in range(15):
        (mem / f"e{i}.md").write_text(body(12))  # 180 + 15 = 195 行
    grow = pre("Edit", {"file_path": str(mem / "e0.md"), "old_string": "line 0\n", "new_string": "".join(f"n{i}\n" for i in range(7))})
    report(grow.returncode == 2 and "总行数 201" in grow.stderr, "Edit 后总行数 201 拦下")

    (mem / "e1.md").write_text(body(40))  # 已经超限的旧条目
    shrink = pre("Edit", {"file_path": str(mem / "e1.md"), "old_string": "line 0\nline 1\n", "new_string": ""})
    report(shrink.returncode == 0, "已超限的目录照样能缩")
    multi = pre("MultiEdit", {"file_path": str(mem / "e1.md"), "edits": [{"old_string": "line 2\n", "new_string": "a\nb\nc\n"}]})
    report(multi.returncode == 2, "已超限的条目继续变长拦下（MultiEdit）")

    other = home / ".claude/projects/other/memory"
    other.mkdir(parents=True)
    report(pre("Write", {"file_path": str(other / "a.md"), "content": body(3)}).returncode == 0, "上限按项目各算各的")

    bash = tool(home, "PostToolUse", "Bash", {"command": f"echo x >> {mem}/e1.md"}, session="c1")
    report(bash.returncode == 2 and "记忆超限" in bash.stderr and "cap" in bash.stderr, "Bash 改完超限会提醒")


def commit_cases(home, workdir):
    projects = home / ".claude/projects"
    gitdir = workdir / "claude-memory.git"
    subprocess.run(["git", "init", "-q", "--separate-git-dir", str(gitdir), str(projects)], check=True)
    (projects / ".gitignore").write_text("/*\n!/.gitignore\n!/*/\n/*/*\n!/*/memory/\n")
    (projects / "p/abc.jsonl").write_text("transcript\n")
    mem = projects / "p/memory/a.md"
    mem.write_text("---\nname: a\n---\n依据：推断\n")

    prompt(home, "shift 的 land 只合本地 main", session="s4")
    post = tool(home, "PostToolUse", "Write", {"file_path": str(mem)}, session="s4")
    git = ["git", "-C", str(projects)]
    log = subprocess.run(git + ["log", "-1", "--format=%B"], capture_output=True, text=True).stdout
    short = subprocess.run(git + ["rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    files = subprocess.run(git + ["ls-files"], capture_output=True, text=True).stdout.split()
    report("session: s4" in log and "只合本地 main" in log, "commit 带会话 id 和当时用户的消息")
    report("p/memory/a.md" in files and "p/abc.jsonl" not in files, "只收记忆文件，不收会话记录")
    context = json.loads(post.stdout or "{}").get("hookSpecificOutput", {}).get("additionalContext", "")
    report(post.returncode == 0 and short and short in context and "记忆变化" in context, "commit 后提醒模型在汇报里列记忆变化和 commit 号")

    head = subprocess.run(git + ["rev-parse", "HEAD"], capture_output=True, text=True).stdout
    tool(home, "PostToolUse", "Edit", {"file_path": str(home / "repo/x.md")}, session="s4")
    after = subprocess.run(git + ["rev-parse", "HEAD"], capture_output=True, text=True).stdout
    report(head == after, "改别的文件不产生 commit")


def broken_repo_cases(home):
    projects = home / ".claude/projects"
    (projects / ".git").write_text(f"gitdir: {home}/gone.git\n")
    result = tool(home, "PostToolUse", "Write", {"file_path": str(projects / "p/memory/b.md")}, session="b1")
    report(result.returncode == 2 and "记忆仓库打不开" in result.stderr, "记忆仓库丢了不再静默跳过")


with tempfile.TemporaryDirectory() as tmp:
    home = Path(tmp) / "home"
    (home / ".claude/projects/p/memory").mkdir(parents=True)
    detection_cases(home)
    no_approval_cases(home)
    provenance_cases(home)
    cap_cases(home)
    commit_cases(home, Path(tmp))

with tempfile.TemporaryDirectory() as tmp:
    home = Path(tmp) / "home"
    (home / ".claude/projects/p/memory").mkdir(parents=True)
    broken_repo_cases(home)

print(f"\n{'全部通过' if not failed else f'{failed} 项失败'}")
raise SystemExit(1 if failed else 0)
