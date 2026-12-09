#!/usr/bin/env python3
"""hooks/block-subagent-git.py：子代理的 git 写操作拦下，主线程和只读命令放行。跑法：python3 tests/test_block_subagent_git.py"""
import json
import subprocess
import sys
from pathlib import Path

HOOK = Path(__file__).resolve().parent.parent / "hooks" / "block-subagent-git.py"
CASES = [
    # (是否在子代理里, 命令, 期望退出码)
    (True, "git stash", 2),
    (True, "git -C /a/b checkout main", 2),
    (True, 'git -c user.name=t commit -m "x"', 2),
    (True, "cd repo && git reset --hard HEAD", 2),
    (True, "git push origin main", 2),
    (True, "git status && git diff", 0),
    (True, "git log --oneline -5", 0),
    (True, "git show HEAD:file", 0),
    # 已知误判：引号里的 git 子命令也拦（偏严，不会漏放）。要修就像 require-commit-verify-rollback.py 那样只认命令位置。
    (True, "grep -r 'git stash' docs", 2),
    (True, "legit-stash run", 0),
    (False, "git stash", 0),
    (False, "git commit -m x", 0),
]


def main():
    failed = 0
    for in_subagent, command, expected in CASES:
        payload = {"tool_input": {"command": command}, **({"agent_id": "a1"} if in_subagent else {})}
        r = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(payload), capture_output=True, text=True)
        ok = r.returncode == expected
        failed += not ok
        where = "子代理" if in_subagent else "主线程"
        print(f"{'ok  ' if ok else 'FAIL'} {where} {command!r} -> {r.returncode}（期望 {expected}）")
    print("\nall passed" if not failed else f"\n{failed} failed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
