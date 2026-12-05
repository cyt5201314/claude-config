#!/usr/bin/python3
"""记忆护栏：模型自己判断、自己写 ~/.claude/projects/*/memory/，用户事后看改动、不对就 revert。

一个脚本接三个事件（~/.claude/settings.json 注册）：
- UserPromptSubmit：记下本会话用户最新一条消息，commit 时写进 message，方便事后看「当时在聊什么」。
- PreToolUse(Write|Edit|MultiEdit|NotebookEdit|Bash)：写记忆前查两件事，不满足就 exit 2 让模型改：
  - 总量上限（每个项目的 memory/ 各算各的）：条目数、单文件行数、总行数。先算出改完的样子，
    哪一项超限且比改之前更多就拦；已经超限的目录照样能删、能缩。
  - 新写的条目（Write，MEMORY.md 除外）要有「依据：」行：用户原话，或「推断」加理由。
  Bash 改的预测不了，只在 PostToolUse 查上限。
- PostToolUse(同上)：改了记忆目录就在本地记忆仓库 commit 一次，并提醒模型在汇报里列「记忆变化」，
  用户靠这一行事后审、git revert 回滚。没有 projects/.git 时跳过；有 .git 但仓库打不开就报给模型。

来由：2026-11 自动记忆无规则写入，冗余和错误记忆每次开工都干扰，用户因此关了记忆功能，
随后改成「用户当条消息批准才能写」。2026-12-05 用户决定改回由模型判断、事后审，
靠上限让记忆一直短到用户能整份看完，靠依据行区分用户说的和模型推断的，靠 git 回滚。
记忆仓库只在本机、不设 remote：记忆里有公司和项目信息，claude-config 是公开仓库。
"""
import json
import re
import subprocess
import sys
from pathlib import Path

HOME = Path.home()
PROJECTS = HOME / ".claude" / "projects"
PROMPTS = HOME / ".claude" / "memory-gate"

MAX_ENTRIES = 15  # 不含 MEMORY.md
MAX_FILE_LINES = 25
MAX_TOTAL_LINES = 200
INDEX = "MEMORY.md"
PROVENANCE = re.compile(r"^\s*(?:\*\*)?依据(?:\*\*)?\s*[:：]", re.M)

MEMORY_IN_COMMAND = re.compile(r"\.claude/projects\b.*?/memory(?:/|\b)(?!-)", re.S)
MEMORY_PATH = re.compile(r"/memory(?:/|\b)(?!-)")
SEGMENT_BREAK = re.compile(r"&&|\|\||[;|]")
HARMLESS_REDIRECT = re.compile(r"\d?>\s*/dev/null|\d?>&\d")
WRITES_IN_COMMAND = re.compile(
    r">|\btee\b|\bsed\s+(?:-\w+\s+)*-i|\bperl\s+-\w*i|\b(?:rm|mv|cp|touch|mkdir|ln|truncate|rsync)\b"
    r"|\b(?:python3?|node|ruby)\b"
    r"|\bgit\b(?:\s+-C\s+\S+)?\s+(?:checkout|reset|restore|revert|rm|mv|stash|clean|commit|apply|am)\b"
)
FILE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}

CAP_ADVICE = (
    "先合并重复条目、删掉过时或能从代码 / git 推出来的条目，或者把已稳定的经验改成测试、hook、仓库文档再删记忆，"
    "删了什么写进汇报的「记忆变化」。不要为了过检查把内容压成看不懂的短句。"
)


def prompt_file(session_id):
    return PROMPTS / f"{re.sub(r'[^A-Za-z0-9_-]', '_', session_id or 'unknown')}.json"


def memory_dir_of(path):
    if not path:
        return None
    resolved = Path(path).expanduser().resolve()
    try:
        relative = resolved.relative_to(PROJECTS.resolve())
    except ValueError:
        return None
    if len(relative.parts) >= 2 and relative.parts[1] == "memory":
        return PROJECTS.resolve() / relative.parts[0] / "memory"
    return None


def touches_memory(data):
    tool = data.get("tool_name")
    tool_input = data.get("tool_input") or {}
    if tool in FILE_TOOLS:
        return memory_dir_of(tool_input.get("file_path") or tool_input.get("notebook_path")) is not None
    if tool == "Bash":
        command = tool_input.get("command") or ""
        if not MEMORY_IN_COMMAND.search(command):
            return False
        segments = SEGMENT_BREAK.split(HARMLESS_REDIRECT.sub("", command))
        return any(MEMORY_PATH.search(s) and WRITES_IN_COMMAND.search(s) for s in segments)
    return False


def snapshot(memdir):
    """{相对路径: 行数}，只算 .md。"""
    if not memdir.is_dir():
        return {}
    return {
        str(p.relative_to(memdir)): len(p.read_text(errors="replace").splitlines())
        for p in memdir.rglob("*.md")
        if p.is_file()
    }


def projected_text(path, tool, tool_input):
    """Write/Edit/MultiEdit 改完之后这个文件的内容；算不出来返回 None。"""
    if tool == "Write":
        return tool_input.get("content") or ""
    current = path.read_text(errors="replace") if path.is_file() else ""
    edits = tool_input.get("edits") if tool == "MultiEdit" else [tool_input]
    for edit in edits or []:
        old, new = edit.get("old_string") or "", edit.get("new_string") or ""
        if old not in current:
            return None
        current = current.replace(old, new) if edit.get("replace_all") else current.replace(old, new, 1)
    return current


def measure(lines_by_file):
    entries = sum(1 for name in lines_by_file if Path(name).name != INDEX)
    return entries, sum(lines_by_file.values())


def cap_problems(before, after):
    """改完超限、且比改之前更多的项。before 为 None 表示不比较（Bash 改完才查）。"""
    problems = []
    entries_after, total_after = measure(after)
    entries_before, total_before = measure(before) if before is not None else (-1, -1)
    if entries_after > MAX_ENTRIES and entries_after > entries_before:
        problems.append(f"条目 {entries_after} 条，上限 {MAX_ENTRIES}")
    if total_after > MAX_TOTAL_LINES and total_after > total_before:
        problems.append(f"总行数 {total_after}，上限 {MAX_TOTAL_LINES}")
    for name, lines in sorted(after.items()):
        previous = before.get(name, -1) if before is not None else -1
        if lines > MAX_FILE_LINES and lines > previous:
            problems.append(f"{name} {lines} 行，单条上限 {MAX_FILE_LINES}")
    return problems


def write_problems(data):
    """Write/Edit/MultiEdit 写记忆前要拦下的理由。"""
    tool = data.get("tool_name")
    if tool not in {"Write", "Edit", "MultiEdit"}:
        return []
    tool_input = data.get("tool_input") or {}
    target = Path(tool_input.get("file_path") or "").expanduser().resolve()
    memdir = memory_dir_of(target)
    text = projected_text(target, tool, tool_input)
    if memdir is None or text is None or target.suffix != ".md":
        return []
    reasons = []
    before = snapshot(memdir)
    problems = cap_problems(before, {**before, str(target.relative_to(memdir)): len(text.splitlines())})
    if problems:
        reasons.append(f"这次写入会让 {memdir.parent.name} 的记忆超限（{'；'.join(problems)}）。{CAP_ADVICE}")
    if tool == "Write" and target.name != INDEX and not PROVENANCE.search(text):
        reasons.append(
            "新记忆要有一行「依据：」：用户说过的写原话（「依据：用户原话「…」」），"
            "自己推断的写「依据：推断，…」加理由。推断出来又不确定的，宁可不记。"
        )
    return reasons


def on_prompt(data):
    PROMPTS.mkdir(parents=True, exist_ok=True)
    prompt_file(data.get("session_id")).write_text(
        json.dumps({"prompt": (data.get("prompt") or "")[:500]}, ensure_ascii=False)
    )


def on_pre_tool(data):
    if not touches_memory(data):
        return
    reasons = write_problems(data)
    if reasons:
        print("已拦截：" + "\n".join(reasons), file=sys.stderr)
        sys.exit(2)


def on_post_tool(data):
    if not touches_memory(data):
        return
    committed, broken = commit_memory(data)
    warnings = [w for w in (broken, bash_cap_warning(data)) if w]
    if warnings:
        print("\n".join(warnings), file=sys.stderr)
        sys.exit(2)
    if committed:
        context = (
            f"记忆改动已进本地记忆仓库（commit {committed}）。"
            "本轮汇报的「结果」里加一行「记忆变化」：新增 / 修改 / 删除了哪条、一句话内容、依据，末尾标 commit 号，"
            "用户靠这一行事后审，不对就 git revert。"
        )
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": context}}, ensure_ascii=False))


def bash_cap_warning(data):
    if data.get("tool_name") != "Bash":
        return None
    over = []
    for memdir in sorted(PROJECTS.glob("*/memory")):
        problems = cap_problems(None, snapshot(memdir))
        if problems:
            over.append(f"{memdir.parent.name}（{'；'.join(problems)}）")
    if not over:
        return None
    return f"记忆超限：{'，'.join(over)}。{CAP_ADVICE}"


def commit_memory(data):
    """commit 这次改动。返回 (短 commit 号或 None, 仓库坏了给模型的提示或 None)。"""
    if not (PROJECTS / ".git").exists():
        return None, None
    git = ["git", "-C", str(PROJECTS), "-c", "user.name=memory-gate", "-c", "user.email=memory-gate@localhost"]
    probe = subprocess.run(git + ["rev-parse", "--git-dir"], capture_output=True, text=True)
    if probe.returncode != 0:
        return None, (
            f"记忆仓库打不开（{probe.stderr.strip()[:200]}），这次记忆改动没有进 git、没法回滚。"
            "在本轮汇报的「没做到 / 不确定」里告诉用户，修法见 claude-config README「记忆护栏」。"
        )
    subprocess.run(git + ["add", "-A"], capture_output=True)
    if subprocess.run(git + ["diff", "--cached", "--quiet"]).returncode == 0:
        return None, None
    saved = prompt_file(data.get("session_id"))
    prompt = json.loads(saved.read_text()).get("prompt", "") if saved.exists() else ""
    tool_input = data.get("tool_input") or {}
    target = tool_input.get("file_path") or tool_input.get("command") or ""
    message = (
        f"memory: {data.get('tool_name')} {target[:120]}\n\n"
        f"session: {data.get('session_id')}\n"
        f"cwd: {data.get('cwd')}\n"
        f"当时用户的消息: {prompt or '(无)'}\n"
    )
    subprocess.run(git + ["commit", "-q", "-F", "-"], input=message, text=True, capture_output=True)
    head = subprocess.run(git + ["rev-parse", "--short", "HEAD"], capture_output=True, text=True)
    return head.stdout.strip() or None, None


HANDLERS = {"UserPromptSubmit": on_prompt, "PreToolUse": on_pre_tool, "PostToolUse": on_post_tool}

if __name__ == "__main__":
    payload = json.load(sys.stdin)
    handler = HANDLERS.get(payload.get("hook_event_name"))
    if handler:
        handler(payload)
