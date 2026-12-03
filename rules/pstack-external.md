# pstack 的外部席位（GPT / Gemini，经本机 CLI）

跑 `/pstack:*` 的方案和 review 面板、例行小改、结果验证、`/swarm` 的 worker、读大文件和调研时适用。云端会话没有这些 CLI，也不适用，照 `pstack-models.md` 那一行跑。

pstack 的 Claude Code 适配文档把非 Claude 的值降成会话模型，等于没换家。下面的席位不走那条，改用 `~/.claude/pstack-ext/seat.py` 调本机 CLI（T3 Code 装在 `~/.t3/tools` 下的 Codex 和 Antigravity，复用它们的登录）。

## 席位

加在 `pstack-models.md` 对应行之后，不替换那一行的 Claude 席位：

- `arena runners`：加 `gpt-6.2-astra max`、`gemini-4-carbon high`
- `arena cross-judge pool`：`gpt-6.2-astra max`、`gemini-4-carbon high`。只派一个，照下面「arena 裁判」
- `interrogate reviewers`：`gpt-6.2-astra max`、`gemini-4-carbon high`，加 `pstack-models.md` 那一行的一个 Claude 席位（`fable high`）。审 Claude 写的代码时照下面「家族」去掉 Fable，只剩两个外部席位；审设计、方案时保留（2026-12-02 用户定）
- poteto-mode 的「Diverse review and design panels」：同 `interrogate reviewers`，不再用 `arena runners` 那一行的 Claude 席位。审 Claude 写的代码时只派两个外部席位；审设计、方案时加一个 `fable high`（2026-12-02 用户定）

写代码的角色（feature、bug-fix、perf-issue、hillclimb 等）不加外部席位。Feature 第 4 步用 arena 写实现时同样不加：arena runners 只派 Claude 席位。

## 例行小改和结果验证

这两个角色整个换成外部席位，不再跑 `pstack-models.md` 里的 `swarm workers: inherit-parent`（2026-12-02 用户定）：

- 例行、机械的小改（poteto-mode 的 trivial mechanical edits，即 `swarm workers`）：`gpt-6.2-sol xhigh`，加 `--write`，`--cwd` 是它自己的 worktree，commit 在自己分支上。
- 结果验证（poteto-mode 的 Verification，原来跟 `swarm workers` 同一个模型）：`gemini-4-neon high`，`--cwd` 是被验分支的独立 worktree。要在 Browser pane 或 iOS Simulator 里操作的验证，席位做不了，由主线程做。
- `/swarm` 的 worker（2026-12-03 用户定）：按 worker 的活分。要改文件的照「例行小改」，用 `gpt-6.2-sol xhigh`；只检查、测量、复现、不改文件的照「结果验证」，用 `gemini-4-neon high`。一个 worker 既改又验就算改文件。要在 Browser pane 或 iOS Simulator 里操作的 worker 由主线程做。

以上都照下面的 brief、派发、退出码走。

## 读大文件、日志、调研

主线程不自己读大文件、长日志，也不自己做多文件调研；交给外部席位读，主线程只收摘要（2026-12-02 用户定）：

- `gpt-6.2-sol high`，默认只读，`--cwd` 用要读的仓库即可。掉线时换 `gemini-4-hydrogen high`（`--cwd` 照下面 Gemini 的隔离要求），这是本角色的顺位，不算擅自换家族。
- brief 要求每条结论附 `文件:行号`；主线程对会据此行动的结论抽查一两条再用。
- 掉线（两个都没出结果）时主线程自己读，汇报里写明。

## 家族

`claude-*` 与 `opus` / `sonnet` / `haiku` / `fable` 是 Claude；`gpt-*` 是 GPT；`gemini-*` 是 Gemini；`grok-*` / `composer-*` 是 Grok。arena 裁判「不同家族」、面板多样性都按这个判。审查一段代码时，去掉写它的那一家的席位。

## 档位

- 非 Claude 的行写的是最终档位，不套 poteto-mode「判断降一档、例行降两档、最难升一档」的调整。极难任务也不升档：不把 GPT 升到 `ultra`，外部席位照列出的档位跑，Gemini 用 `gemini-4-carbon high`（2026-12-02 用户定）。
- GPT 与 Claude 档位不等价：GPT `max` ≈ Claude high～xhigh，GPT `xhigh` ≈ Claude medium。
- Claude（Fable / Opus）的档位上限照 `~/.claude/rules/pstack-effort.md`。

## arena 裁判

照 arena Phase C 只派一个只读裁判：`gpt-6.2-astra max`（默认只读，不用隔离目录）。它照「退出码」算掉线后才换池里的下一个 `gemini-4-carbon high`，这是裁判池的顺位，不算擅自换家族；两个都掉线就照 Phase C 跳过裁判，并在汇报里写明。

## brief

非 Claude 的席位读不到 `~/.claude`，也没有 skill 机制，brief 必须自带：

- 开头：先完整读 poteto-mode 的 SKILL.md（含 Principles 索引），再读 `agents/poteto-agent.md`，以 poteto-agent 身份工作；用到某条原则时读对应 `skills/principle-*/SKILL.md`。给绝对路径，用 `~/.claude/plugins/cache/cursor-plugins/pstack/*/` 下当前版本解析。
- `~/.claude/CLAUDE.md`「pstack poteto-mode」一节的口径（注释、计划落盘位置）。
- 本任务的判据表（CLAUDE.md「开发流程」），它就是交付的 bar；不向用户提问，判据定不了的写进交付里。
- 不派子任务、不 push、不合 main、不改 `~/.claude`；写代码的任务 commit 在自己分支上。

## 派发

brief 写成文件（放 scratchpad），再用 Bash 跑，`run_in_background: true`，多个席位同一条消息发出：

```bash
python3 ~/.claude/pstack-ext/seat.py gpt    --model gpt-6.2-astra   --effort max  --cwd <目录> --brief <brief 文件> --out <结果文件>
python3 ~/.claude/pstack-ext/seat.py gemini --model gemini-4-carbon --effort high --cwd <目录> --brief <brief 文件> --out <结果文件>
# 例行小改、结果验证
python3 ~/.claude/pstack-ext/seat.py gpt    --model gpt-6.2-sol     --effort xhigh --write --cwd <它的 worktree> --brief <brief 文件> --out <结果文件>
python3 ~/.claude/pstack-ext/seat.py gemini --model gemini-4-neon   --effort high  --cwd <被验分支的 worktree> --brief <brief 文件> --out <结果文件>
# 读大文件、日志、调研
python3 ~/.claude/pstack-ext/seat.py gpt    --model gpt-6.2-sol       --effort high --cwd <仓库> --brief <brief 文件> --out <结果文件>
python3 ~/.claude/pstack-ext/seat.py gemini --model gemini-4-hydrogen --effort high --cwd <worktree 或无 .git 副本> --brief <brief 文件> --out <结果文件>
```

跑完读 `--out` 的文件，它就是这个席位的交付。脚本最后会打印 `--cwd` 的 `git status`。

在 Orca 里（有 `ORCA_CLI_COMMAND`）且 `~/.claude/pstack-ext/orca.json` 的 `enabled` 为 true 时，`seat.py` 自己把 CLI 放进一个 Orca 终端标签（标题 `seat <家> <模型> <档位>`）跑，调用方式、`--out`、退出码、stderr 都不变，照常派发即可；`keep_terminal` 定跑完后标签留不留（`on_failure` / `always` / `never`）。Orca 开不了标签时自动退回原来的方式跑。Orca 之外不受影响。

自己的活做完、只剩等席位时，用 Bash 前台跑 `python3 ~/.claude/hooks/wait-background-seats.py --wait`（timeout 600000，不加 `run_in_background`）：最多等 570 秒，说还有席位在跑就再跑一次，都退出后读 `--out`。不要结束这一轮去等：app 在这一轮停下时就把侧栏标成空闲，Stop hook 里 hold 住也不显示进行中（2026-11-28 实测）。忘了的话 Stop hook（`hooks/wait-background-seats.py`）会拦下这次停止，提示你照上面跑。

- **GPT 默认只读**：能读文件、跑命令，写不了（Codex `read-only` 沙箱，2026-11-19 实测拦住了写文件）。裁判和只看代码的审查用默认；要自己写产物的席位（如 arena runner）加 `--write`，这时 `--cwd` 必须是它自己的 worktree。
- **Gemini 关不掉写权限**：带 `--sandbox` 照样写文件、跑命令（同日实测）。`--cwd` 必须是它自己的 git worktree，或一个上下都没有 `.git` 的目录（不带 `.git` 的副本）；主 checkout、装着仓库的父目录、git 报错的目录，脚本都拒绝（退出码 2）。带 `--write` 的 GPT 席位同样受这条检查。brief 里写明「只在当前目录内读写」；跑完看脚本打印的 `git status`，出现 brief 没要求的改动就在汇报里写明。
- **Gemini 不能用 `--mode plan`**：它不给结论，只写一份计划文件等批准。

## 退出码

`0` 成功；`2` 参数或隔离检查不过；`4` 找不到 CLI；`5` CLI 报错（登录、额度、模型名）；`6` 超时（默认 1500 秒，`--timeout` 改）；`7` 席位做了 commit，但 message 缺验证 / 回滚行（`--out` 照常写好）。

`7` 不算掉线：席位的产出照常用，主线程合入前把 stderr 列出的提交改写成带 `Verified:` / `Rollback:` 行的 message（2026-12-03 用户定）。

`5` 且 stderr 显示是模型或额度错误：先换同家族备选重跑（`gpt-6.2-astra` ↔ `gpt-6.2-sol`，`gemini-4-carbon` ↔ `gemini-4-neon`）。`4`、`6`、其他原因的 `5`，或换了还失败：这个席位算掉线，照 pstack 的掉线规则继续（arena 至少留两个 runner），并在汇报里写明哪一家没出结果和退出码。不擅自换到别的家族，不用 Claude 顶替后说成外部席位。例行小改和结果验证的席位掉线时，这一步退回 `pstack-models.md` 那一行（主会话模型）做，汇报里写明是退回 Claude 做的。
