#!/usr/bin/env python3
"""Load the pstack rules only into sessions that run pstack.

~/.claude/rules/pstack-*.md apply to /pstack:* runs alone. settings.json keeps
them out of every session's start (claudeMdExcludes) and registers this hook,
which adds them to the context when pstack starts:

- UserPromptSubmit: the prompt is a /pstack:* command.
- PostToolUse on Skill: Claude invoked a pstack:* skill itself.
- SubagentStart: the session runs pstack, or the agent is a pstack one. A
  subagent inherits the rules loaded at session start, not text added later.
- SessionStart after compaction: the summary no longer carries the rules.

Claude Code replaces one hook's output over 10,000 characters with a 2KB
preview and a file path (measured on 2.1.335). The rules are therefore packed
into PARTS chunks of at most MAX_CHARS, and settings.json registers the hook
once per chunk: `pstack-rules.py` emits chunk 0, `pstack-rules.py 1` chunk 1.
A file that fits in no chunk is named in the last chunk as one to read.
"""
import json
import os
import re
import sys
import time
from pathlib import Path

CLAUDE_DIR = Path.home() / ".claude"
RULES_DIR = Path(os.environ.get("PSTACK_RULES_DIR") or CLAUDE_DIR / "rules")
STATE_DIR = Path(os.environ.get("PSTACK_RULES_STATE_DIR") or CLAUDE_DIR / "cache" / "pstack-rules")
RULES_GLOB = "pstack-*.md"
PARTS = 2
MAX_CHARS = 9500
STATE_TTL_SECONDS = 30 * 86400
PSTACK_COMMAND = re.compile(r"\s*/pstack:")
MARKER = "pstack 规则已注入"
SCOPE = (
    "本会话在跑 pstack。下面各文件与 ~/.claude/rules/ 下的常驻规则同等效力，"
    "适用于这次 /pstack:* 和它派出的子代理（不论 subagent_type）。"
)


def header(part):
    return f"{MARKER}：{SCOPE}" if part == 0 else f"{MARKER}（第 {part + 1} 段，接上一段）。"


def rule_files():
    return sorted(RULES_DIR.glob(RULES_GLOB))


def plan():
    """Returns the text of each chunk and the files that fit in none."""
    chunks = [[header(part)] for part in range(PARTS)]
    unplaced = []
    part = 0
    for path in rule_files():
        block = f"Contents of ~/.claude/rules/{path.name}:\n\n{path.read_text().strip()}"
        while part < PARTS and len("\n\n".join(chunks[part] + [block])) > MAX_CHARS and len(chunks[part]) > 1:
            part += 1
        if part < PARTS and len("\n\n".join(chunks[part] + [block])) <= MAX_CHARS:
            chunks[part].append(block)
        else:
            unplaced.append(path)
    texts = ["\n\n".join(chunk) if len(chunk) > 1 else "" for chunk in chunks]
    if unplaced:
        listing = "\n".join(f"- {path}" for path in unplaced)
        note = f"下面的 pstack 规则超过 hook 的输出上限，没有内联。先用 Read 把它们完整读一遍再继续：\n{listing}"
        texts[-1] = f"{texts[-1] or header(PARTS - 1)}\n\n{note}"
    return texts, unplaced


def state_file(session_id, part):
    return STATE_DIR / f"{re.sub(r'[^A-Za-z0-9_-]', '_', session_id)}.{part}"


def mark_active(session_id, part):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    cutoff = time.time() - STATE_TTL_SECONDS
    for old in STATE_DIR.iterdir():
        if old.stat().st_mtime < cutoff:
            old.unlink(missing_ok=True)
    state_file(session_id, part).touch()


def should_inject(data, part):
    """Each chunk's process keeps its own state file: the processes of one event run in parallel."""
    event = data.get("hook_event_name")
    session_id = data.get("session_id") or ""
    active = bool(session_id) and state_file(session_id, part).exists()

    if event == "UserPromptSubmit":
        if not PSTACK_COMMAND.match(data.get("prompt") or ""):
            return False
        mark_active(session_id, part)
        return True
    if event == "PostToolUse":
        skill = str((data.get("tool_input") or {}).get("skill") or "")
        if data.get("tool_name") != "Skill" or not skill.startswith("pstack:") or active:
            return False
        mark_active(session_id, part)
        return True
    if event == "SubagentStart":
        return active or str(data.get("agent_type") or "").startswith("pstack:")
    if event == "SessionStart":
        if data.get("source") == "clear":
            state_file(session_id, part).unlink(missing_ok=True)
            return False
        return active and data.get("source") == "compact"
    return False


def main():
    part = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    data = json.load(sys.stdin)
    if not should_inject(data, part):
        return 0
    text = plan()[0][part]
    if text:
        print(json.dumps({
            "hookSpecificOutput": {"hookEventName": data["hook_event_name"], "additionalContext": text},
        }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
