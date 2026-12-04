#!/usr/bin/env python3
"""hooks/pstack-rules.py：pstack 规则只在跑 pstack 的会话里注入。
跑法：python3 tests/test_pstack_rules.py（最后一段检查本机 ~/.claude 的接线，没接就报错）"""
import fnmatch
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOOK = ROOT / "hooks" / "pstack-rules.py"
HOOK_COMMAND = "pstack-rules.py"
failed = 0

sys.path.insert(0, str(HOOK.parent))
hook = __import__("pstack-rules")


def check(name, ok, detail=""):
    global failed
    failed += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}{'' if ok else '：' + str(detail)}")


def run(event, rules_dir, state_dir, part=0, **fields):
    env = {**os.environ, "PSTACK_RULES_DIR": str(rules_dir), "PSTACK_RULES_STATE_DIR": str(state_dir)}
    proc = subprocess.run(
        [sys.executable, str(HOOK)] + ([str(part)] if part else []),
        input=json.dumps({"hook_event_name": event, "session_id": "s1", **fields}),
        capture_output=True, text=True, env=env,
    )
    assert proc.returncode == 0, proc.stderr
    if not proc.stdout.strip():
        return None
    out = json.loads(proc.stdout)["hookSpecificOutput"]
    assert out["hookEventName"] == event
    return out["additionalContext"]


with tempfile.TemporaryDirectory() as tmp:
    rules, state = Path(tmp) / "rules", Path(tmp) / "state"
    rules.mkdir()
    (rules / "pstack-a.md").write_text("# A\n规则甲\n")
    (rules / "pstack-b.md").write_text("# B\n规则乙\n")
    (rules / "ui-copy.md").write_text("不是 pstack 的规则\n")

    check("普通消息不注入", run("UserPromptSubmit", rules, state, prompt="帮我看看 /pstack:poteto-mode 是什么") is None)
    check("没跑 pstack 的会话：子代理不注入",
          run("SubagentStart", rules, state, agent_type="general-purpose") is None)
    check("没跑 pstack 的会话：压缩后不注入", run("SessionStart", rules, state, source="compact") is None)
    check("pstack 自己的子代理：会话没跑 pstack 也注入",
          "规则甲" in (run("SubagentStart", rules, state, agent_type="pstack:poteto-agent") or ""))
    check("别的 skill 不注入",
          run("PostToolUse", rules, state, tool_name="Skill", tool_input={"skill": "verify"}) is None)

    text = run("PostToolUse", rules, state, tool_name="Skill", tool_input={"skill": "pstack:arena"}) or ""
    check("模型自己调 pstack skill：注入全部 pstack-*.md",
          "规则甲" in text and "规则乙" in text and "不是 pstack" not in text, text)
    check("同一会话再调 pstack skill：不重复注入",
          run("PostToolUse", rules, state, tool_name="Skill", tool_input={"skill": "pstack:swarm"}) is None)
    check("敲 /pstack:* 每次都注入",
          "规则甲" in (run("UserPromptSubmit", rules, state, prompt="/pstack:poteto-mode 做 X") or ""))
    check("跑了 pstack 的会话：任何子代理都注入",
          "规则乙" in (run("SubagentStart", rules, state, agent_type="general-purpose") or ""))
    check("跑了 pstack 的会话：压缩后再注入", "规则甲" in (run("SessionStart", rules, state, source="compact") or ""))
    check("跑了 pstack 的会话：启动 / 恢复不注入", run("SessionStart", rules, state, source="resume") is None)
    check("规则一段放得下：第 2 段不出东西",
          run("UserPromptSubmit", rules, state, part=1, prompt="/pstack:arena") is None)
    for part in range(hook.PARTS):
        run("SessionStart", rules, state, part=part, source="clear")
    check("/clear 之后回到没跑 pstack 的状态",
          run("SubagentStart", rules, state, agent_type="general-purpose") is None)

    (rules / "pstack-c.md").write_text("丙" * (hook.MAX_CHARS - 200))
    first = run("PostToolUse", rules, state, tool_name="Skill", tool_input={"skill": "pstack:arena"}) or ""
    second = run("PostToolUse", rules, state, part=1, tool_name="Skill", tool_input={"skill": "pstack:arena"}) or ""
    check("一段放不下：前面的在第 1 段，放不下的整份进第 2 段",
          "规则甲" in first and "丙丙" not in first and "丙丙" in second and "规则甲" not in second,
          (first[:80], second[:80]))
    check("两段各自去重：第 1 段先标记不影响第 2 段注入", "丙丙" in second)
    check("每段都不超过 hook 的输出上限", max(len(first), len(second)) <= hook.MAX_CHARS, (len(first), len(second)))
    check("第 2 段的子代理注入", "丙丙" in (run("SubagentStart", rules, state, part=1, agent_type="general-purpose") or ""))

    (rules / "pstack-d.md").write_text("丁" * (hook.MAX_CHARS + 1))
    second = run("UserPromptSubmit", rules, state, part=1, prompt="/pstack:arena") or ""
    check("哪一段都放不下的文件：在最后一段列成要读的文件",
          str(rules / "pstack-d.md") in second and "丁丁" not in second and "丙丙" in second, second[-200:])

hook.RULES_DIR = ROOT / "rules"
texts, unplaced = hook.plan()
sizes = [len(text) for text in texts]
check(f"仓库里的 pstack 规则都能内联（各段 {sizes} 字符，每段上限 {hook.MAX_CHARS}）",
      sizes[0] > 0 and not unplaced and max(sizes) <= hook.MAX_CHARS,
      f"{[p.name for p in unplaced]} 放不进 {hook.PARTS} 段，只会被列成要读的文件——删减 rules/pstack-*.md 或加大 PARTS")

settings_path = Path.home() / ".claude" / "settings.json"
if not settings_path.exists():
    print("skip: 本机没有 ~/.claude/settings.json")
else:
    settings = json.loads(settings_path.read_text())
    excludes = settings.get("claudeMdExcludes") or []
    for rule in sorted((ROOT / "rules").glob("pstack-*.md")):
        paths = [str(rule), str(Path.home() / ".claude" / "rules" / rule.name)]
        missing = [p for p in paths if not any(fnmatch.fnmatch(p, pattern) for pattern in excludes)]
        check(f"settings.json 的 claudeMdExcludes 排除 {rule.name}", not missing,
              f"{missing} 没被排除，这个文件会进每个会话")
    for event in ("UserPromptSubmit", "PostToolUse", "SubagentStart", "SessionStart"):
        groups = (settings.get("hooks") or {}).get(event) or []
        commands = [h.get("command", "") for g in groups for h in g.get("hooks", [])]
        wired = {int(c.split()[-1]) if c.split()[-1].isdigit() else 0 for c in commands if HOOK_COMMAND in c}
        check(f"settings.json 的 {event} 注册了 {HOOK_COMMAND} 的全部 {hook.PARTS} 段",
              wired == set(range(hook.PARTS)), f"只注册了第 {sorted(p + 1 for p in wired)} 段，缺的那段不会注入")
    link = Path.home() / ".claude" / "hooks" / HOOK_COMMAND
    check("~/.claude/hooks/pstack-rules.py 指向本仓库", link.exists() and link.resolve() == HOOK.resolve(),
          f"ln -s {HOOK} {link}")

sys.exit(1 if failed else 0)
