#!/bin/bash
# 本机安装入口：把 ~/.claude 下的规则、hook、skill 软链接到本仓库，并在 settings.json 里注册 hook。
# 可以重复跑：已经装好的跳过；同名的旧文件先移到 ~/.claude/setup-backup-<时间>/ 再链接，不删除。
# 备份不留在原地：skills/ 里的备份会被当成另一个 skill 加载。
# settings.json 只补缺的 hook 注册，其他设置不动。云端用 cloud-setup.sh。
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
DEST="$HOME/.claude"
BACKUP="$DEST/setup-backup-$(date +%Y%m%d%H%M%S)"

[ "$(uname)" = Darwin ] || { echo "只支持 macOS；云端用 cloud-setup.sh" >&2; exit 1; }
# 没装命令行工具时 /usr/bin/python3 只是个占位程序，hook 会全部跑不起来
xcode-select -p >/dev/null 2>&1 || { echo "先安装命令行工具：xcode-select --install" >&2; exit 1; }

link() {
  local src="$1" dst="$2"
  if [ -L "$dst" ] && [ "$(readlink "$dst")" = "$src" ]; then
    echo "已就绪  $dst"
    return
  fi
  if [ -e "$dst" ] || [ -L "$dst" ]; then
    local saved="$BACKUP/${dst#"$DEST"/}"
    mkdir -p "$(dirname "$saved")"
    mv "$dst" "$saved"
    echo "已备份  $saved"
  fi
  ln -s "$src" "$dst"
  echo "已链接  $dst"
}

mkdir -p "$DEST/hooks" "$DEST/skills"
link "$REPO/CLAUDE.md" "$DEST/CLAUDE.md"
link "$REPO/rules" "$DEST/rules"
for src in "$REPO"/hooks/*.py; do
  link "$src" "$DEST/hooks/$(basename "$src")"
done
for src in "$REPO"/skills/*/; do
  src="${src%/}"
  link "$src" "$DEST/skills/$(basename "$src")"
done

/usr/bin/python3 - "$DEST/settings.json" "$BACKUP" <<'PY'
import json
import os
import shutil
import sys
from pathlib import Path

EDIT_OR_BASH = "Write|Edit|MultiEdit|NotebookEdit|Bash"
# (事件, matcher, 脚本)；新增 hook 时在这里加一行
HOOKS = [
    ("PreToolUse", "Bash", "block-subagent-git.py"),
    ("PreToolUse", "Bash", "require-commit-verify-rollback.py"),
    ("PreToolUse", EDIT_OR_BASH, "memory-gate.py"),
    ("UserPromptSubmit", None, "memory-gate.py"),
    ("PostToolUse", EDIT_OR_BASH, "memory-gate.py"),
]

path = Path(sys.argv[1]).resolve()
existed = path.exists()
try:
    settings = json.loads(path.read_text(encoding="utf-8")) if existed else {}
except ValueError as error:
    sys.exit(f"settings.json 不是合法 JSON，没有改动：{error}")

hooks = settings.setdefault("hooks", {})
added = []
for event, matcher, script in HOOKS:
    groups = hooks.setdefault(event, [])
    # 同一事件里已经注册过就不动，matcher 改过也保留
    if any(script in hook.get("command", "") for group in groups for hook in group.get("hooks", [])):
        continue
    group = next((g for g in groups if g.get("matcher") == matcher), None)
    if group is None:
        group = {"matcher": matcher} if matcher else {}
        groups.append(group)
    command = f"/usr/bin/python3 ~/.claude/hooks/{script}"
    group.setdefault("hooks", []).append({"type": "command", "command": command})
    added.append(f"{event} {script}")

if not added:
    print("已就绪  settings.json 的 hook 注册")
    sys.exit()
if existed:
    backup = Path(sys.argv[2])
    backup.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, backup / "settings.json")
    print(f"已备份  {backup / 'settings.json'}")
temp = path.with_name(path.name + ".tmp")
temp.write_text(json.dumps(settings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
os.chmod(temp, 0o600)
os.replace(temp, path)
for item in added:
    print(f"已注册  {item}")
PY

echo "完成。新开的 Claude Code 会话生效。"
