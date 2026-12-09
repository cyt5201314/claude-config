#!/usr/bin/python3
"""PreToolUse(Bash) hook：子代理里禁止 git 写操作，主线程不受影响。

来由：2026-08 一个 review 子代理为比版本 `git stash` 后没还原，吞掉了主线程未提交的改动
（stash 栈所有 worktree 共用，隔离 worktree 也挡不住）。
判定：hook 输入带 agent_id = 在子代理里触发。命中就 exit 2，stderr 会回给子代理。
"""
import json
import re
import sys

BLOCKED = "stash|checkout|switch|restore|reset|commit|merge|rebase|push|clean"
# git 之后允许跟全局选项（-C <路径>、-c k=v、--xxx[=v]），再接被禁的子命令
ARG = r"""(?:"[^"]*"|'[^']*'|\S+)"""
PATTERN = re.compile(
    rf"(?<![\w-])git(?:\s+(?:-C\s+{ARG}|-c\s+{ARG}|--[\w-]+(?:={ARG})?))*\s+({BLOCKED})\b"
)

data = json.load(sys.stdin)
if not data.get("agent_id"):
    sys.exit(0)

command = (data.get("tool_input") or {}).get("command") or ""
match = PATTERN.search(command)
if not match:
    sys.exit(0)

print(
    f"已拦截：子代理不能执行 git {match.group(1)}（会改动主线程的工作区或 stash）。"
    "git 写操作只能由主线程做；要比较版本，请向主线程要 git diff / git show 的输出。",
    file=sys.stderr,
)
sys.exit(2)
