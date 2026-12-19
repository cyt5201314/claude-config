# claude-config

本机和 Claude Code 云端会话共用的 `CLAUDE.md`（用户级规则）和 commit 检查，只在这里维护。

## 本机

`~/.claude/CLAUDE.md` 是指向本仓库 `CLAUDE.md` 的软链接。改规则 = 编辑后 `git push`。

`~/.claude/hooks/require-commit-verify-rollback.py` 也是软链接，指向 `hooks/` 下的同名文件，在 `~/.claude/settings.json` 里注册成 PreToolUse Bash hook。

`~/.claude/hooks/block-subagent-git.py` 同样软链接到 `hooks/`，同样注册成 PreToolUse Bash hook：子代理里的 git 写操作（stash、checkout、commit、push 等）一律拦下，主线程不受影响。来由：2026-08 一个子代理 `git stash` 后没还原，吞掉了主线程未提交的改动。新机器：`ln -s ~/Documents/workspace/claude-config/hooks/block-subagent-git.py ~/.claude/hooks/block-subagent-git.py`，再在 settings.json 的 PreToolUse `Bash` 下注册 `/usr/bin/python3 ~/.claude/hooks/block-subagent-git.py`。测试：`python3 tests/test_block_subagent_git.py`。

### 记忆护栏

`hooks/memory-gate.py`：记什么由模型自己判断、自己写 `~/.claude/projects/*/memory/`，用户事后看（2026-12-05 从「当条消息批准才能写」改过来）。每次改动自动 commit 到本地记忆仓库，hook 提醒模型在汇报「结果」里列一行「记忆变化」（哪条、内容、依据、commit 号），不对就 revert。

- `~/.claude/hooks/memory-gate.py` 软链接到这里，在 `~/.claude/settings.json` 的 `UserPromptSubmit`、`PreToolUse`、`PostToolUse` 各注册一次（后两个 matcher：`Write|Edit|MultiEdit|NotebookEdit|Bash`）。UserPromptSubmit 只记下用户最新一条消息，写进 commit message。
- 总量上限，每个项目的 `memory/` 各算各的：条目最多 15 条（不含 `MEMORY.md`）、单条最多 25 行、合计最多 200 行。Write / Edit 先算改完的结果，超限且比原来多就拦下，让模型先合并、删除或把稳定的经验改成测试 / hook；已超限的目录照样能删、能缩。Bash 改的改完再查，超限就提醒。数字在 `memory-gate.py` 开头。
- 新写的条目（`MEMORY.md` 除外）要有「依据：」行：用户原话，或「推断」加理由，没有就拦下。审的时候先看标「推断」的。
- 记忆仓库的工作区是 `~/.claude/projects`，`.gitignore` 只放行 `*/memory/`；git 目录在 `~/Documents/workspace/claude-memory.git`，不设 remote（记忆里有公司信息，本仓库是公开的）。看记录：`git -C ~/.claude/projects log -p`；撤销一次改动：`git -C ~/.claude/projects revert <commit>`。`.git` 在但仓库打不开（git 目录被移走或删了）时，改记忆后 hook 会告诉模型这次没进 git；重建见下面「新机器」的第二、三条。
- 测试：`python3 tests/test_memory_gate.py`。

新机器：

```bash
ln -s ~/Documents/workspace/claude-config/hooks/memory-gate.py ~/.claude/hooks/memory-gate.py
git init --separate-git-dir ~/Documents/workspace/claude-memory.git ~/.claude/projects
printf '/*\n!/.gitignore\n!/*/\n/*/*\n!/*/memory/\n' > ~/.claude/projects/.gitignore
```

### UI 小字检查

`ui-copy-check/check.mjs`：用本机 Chrome（headless，经 DevTools 协议，无 npm 依赖）打开项目 `ui-copy.json` 里列出的屏，量首屏 ≤13px 的文字条数（超过 `ui-copy.baseline.json` 就失败，只减不增）、同屏重复的数字、每屏禁词 / 必现词。`cdp` 字段可以接到已经在跑的浏览器或 Electron（加 `--remote-debugging-port` 启动）。测试：`node --test tests/test_ui_copy_check.mjs`。

### 规则和 skill

- `~/.claude/rules` → `rules/`（整个目录软链接）。`ui-copy.md`：做 UI 时文案默认少写，交付前按六类删掉或下沉辅助小字；有界面的项目接 `ui-copy-check/check.mjs`。
- `~/.claude/skills/yomiyasu`、`~/.claude/skills/kien-mode` 软链接到 `skills/` 下的同名目录。

新机器：

```bash
R=~/Documents/workspace/claude-config
ln -s $R/rules ~/.claude/rules
ln -s $R/skills/yomiyasu ~/.claude/skills/yomiyasu
ln -s $R/skills/kien-mode ~/.claude/skills/kien-mode
```

## 云端

claude.ai/code → 输入框上方云图标 → 环境齿轮 → Setup script：

```bash
#!/bin/bash
curl -fsSL https://raw.githubusercontent.com/cyt5201314/claude-config/main/cloud-setup.sh | bash || true
```

`cloud-setup.sh` 装 `CLAUDE.md`，并把 commit 检查装成 git `commit-msg` hook（全局 `core.hooksPath`）。不走 Claude Code 的 hook：Anthropic 托管环境不跑用户级 settings 里的 hook。

`skills/` 下每个目录整包装到云端的 `~/.claude/skills/<名字>`（下载仓库 tarball，同名目录先删再放）。现有：`yomiyasu`（日语推敲，上游 nanaism，MIT）、`kien-mode`（本人的工作方式，只在敲 `/kien-mode` 时加载）。本机 `~/.claude/skills/yomiyasu` 是指向 `skills/yomiyasu` 的软链接，改 skill = 改这里再 `git push`。

本机 `~/.claude/skills` 里其余的 skill（TikTok 投稿、TikTok Shop、Paseo、Orca 等）不同步：依赖本机的 app 或登录态（2026-12-03 定）。

环境快照最多缓存约 7 天；push 后要立刻生效，就改一下 setup script 里的任意注释触发重建。
新会话里 `/context` 能看到 `/root/.claude/CLAUDE.md`，`git config --global core.hooksPath` 输出 `/root/.claude/git-hooks`，且 `ls ~/.claude/skills` 列出 `yomiyasu` 即生效。

## 验证

```bash
python3 tests/test_commit_check.py
python3 tests/test_block_subagent_git.py
python3 tests/test_memory_gate.py
node --test tests/test_ui_copy_check.mjs
```
