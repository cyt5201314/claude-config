#!/bin/bash
# 云端环境 setup script 的入口：装用户级 CLAUDE.md、commit 检查、pstack 和 skills/ 下的 skill。本机不用跑。
set -euo pipefail

RAW="${CLAUDE_CONFIG_RAW:-https://raw.githubusercontent.com/cyt5201314/claude-config/main}"
TARBALL="${CLAUDE_CONFIG_TARBALL:-https://codeload.github.com/cyt5201314/claude-config/tar.gz/main}"
PSTACK_TARBALL="${PSTACK_TARBALL:-https://codeload.github.com/cursor/plugins/tar.gz/main}"
CLAUDE_BIN="${CLAUDE_BIN:-claude}"

mkdir -p ~/.claude/git-hooks
curl -fsSL "$RAW/CLAUDE.md" -o ~/.claude/CLAUDE.md
curl -fsSL "$RAW/hooks/require-commit-verify-rollback.py" -o ~/.claude/git-hooks/commit-msg
chmod +x ~/.claude/git-hooks/commit-msg
git config --global core.hooksPath ~/.claude/git-hooks

# skill 是多文件目录，raw 地址一个个拉不现实，整包下载后只取要的几层
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
mkdir "$tmp/config"
curl -fsSL "$TARBALL" | tar -xzf - -C "$tmp/config" --strip-components=1

# CLI 卡住会让 setup 超过快照的时间上限，所以限时；本机测试用的 macOS 没有 timeout
limited() {
  if command -v timeout >/dev/null 2>&1; then timeout 120 "$@"; else "$@"; fi
}

# pstack 首选装成插件，命令带 pstack: 前缀，和本机、CLAUDE.md 的写法一致。
# 装不成（没有 claude CLI、克隆失败）就把 skill 和 agent 直接放进 ~/.claude，这时命令没有前缀。
# 在 `||` 左边调用时 set -e 不生效，必须成功的步骤自己 return。
install_pstack() {
  local market=~/.claude/plugins/marketplaces/cursor-plugins
  local mode=plugin
  mkdir -p ~/.claude/rules ~/.claude/skills ~/.claude/agents
  cp "$tmp"/config/rules/pstack-*.md ~/.claude/rules/ || return 1

  if command -v "$CLAUDE_BIN" >/dev/null 2>&1; then
    limited "$CLAUDE_BIN" plugin marketplace add cursor/plugins </dev/null || true
    limited "$CLAUDE_BIN" plugin install pstack@cursor-plugins --scope user </dev/null || true
  fi

  if ! ls -d ~/.claude/plugins/cache/cursor-plugins/pstack/*/skills >/dev/null 2>&1; then
    mode=unprefixed
    mkdir -p "$tmp/plugins" "$market"
    curl -fsSL "$PSTACK_TARBALL" | tar -xzf - -C "$tmp/plugins" --strip-components=1 || return 1
    # CLAUDE.md 让 control-ui / control-cli 从 marketplace 克隆里的 cursor-team-kit 读
    [ -d "$market/cursor-team-kit" ] || cp -R "$tmp/plugins/cursor-team-kit" "$market/" || return 1
    local src name
    for src in "$tmp"/plugins/harness/pstack/claude-code/skills/*/; do
      name="$(basename "$src")"
      rm -rf ~/.claude/skills/"$name"
      cp -R "$src" ~/.claude/skills/"$name" || return 1
    done
    cp "$tmp"/plugins/harness/pstack/claude-code/agents/*.md ~/.claude/agents/ || return 1
  fi

  rm -rf ~/.claude/skills/deslop
  cp -R "$market/cursor-team-kit/skills/deslop" ~/.claude/skills/deslop || return 1
  echo "pstack: $mode"
}
install_pstack || echo "pstack: failed" >&2

# 放在 pstack 之后：无前缀模式下，本仓库的中文版 sharpen / reframe 要盖过 pstack 的同名 skill
for src in "$tmp"/config/skills/*/; do
  [ -d "$src" ] || continue
  name="$(basename "$src")"
  rm -rf ~/.claude/skills/"$name"
  cp -R "$src" ~/.claude/skills/"$name"
done
