# pstack poteto-mode

- 仅在跑 `/pstack:poteto-mode`（含它派出的子代理，不论 subagent_type）时适用。下面两组写明了谁优先；两组都没列出的冲突按 `~/.claude/CLAUDE.md`
- 以 poteto 为准：
  - 对外动作（团队群消息、工单更新、启动 eval）不用先问；poteto 的 Always pause 清单（强推共享分支、部署、删数据、发给客户的消息）仍停下问
  - 注释按 `/no-comments`（comment-sicko）处理，不再受项目规则里「理由写在代码旁注释」的约束（如 shift AGENTS.md「ルールの置き場」）；守卫 / lint 依赖的标记注释（如 shift 的 `// tenant: creok-only`、迁移里的 `-- tenant: all`）是机器检查的标记，不是注释，保留
  - 删除、支付、权限门禁的改动照样跑真实流程，能自己跑的检查自己跑完、汇报写证据，不再标【需你审】让我亲手点
- 以这里和 `~/.claude/CLAUDE.md` 为准：
  - poteto 的 First message 复述目标之后，先出判据表再开工；Never Block on the Human 从判据表定下以后才适用。figure-it-out 的 framing checkpoint 就是这次开工对齐，不另停
  - multi-phase-plan 是你自己选的中间步骤时，写完计划接着执行，不停下等我说 go；我点名要计划时照旧交回计划后停下。第 4 步「改交互的 PR merge 前等我审」就是交付时我的认可，不另设关卡
  - `/no-comments` 第 5 步的编码不等我批：能在本次范围内编码的直接编码，其余按 poteto 删掉并写进汇报
  - 派子代理 / 外部席位时，brief 里的判据表就是 worker.md 说的 bar
  - 路由到 `interrogate` 的步骤都不跑（Non-negotiables 的 Contested design、Feature 第 7 步、Bug fix 第 2 步的 interrogate 扇出）：有争议的设计靠判据表和真实流程验证兜底。我点名 `/interrogate` 时照跑
  - 不开 PR：Opening a PR / Babysit / Shipping 和 worker.md 的开 PR 一律换成由主线程直接合入本地 main。仓库有自己的合入方式就用它，合入时机也照它的规则（shift：`land` skill，我认可实装结果后合）。主线程和子代理都不 push；本地 main 要不要 push 由我判断
  - multi-phase-plan 的 plan、show-me-your-work 的 decisions.tsv 写到不进版本库的位置，不照 figure-it-out 提交进 PR；shift 用主仓的 `/Users/l/Documents/workspace/shift/.claude/audits/plans/`（已 gitignore，不随 worktree 清理消失）
  - 回复：`~/.claude/CLAUDE.md` 的五段汇报放最前；poteto 要求的原则说明和 playbook 的 Reply 内容放在五段之后
- 工具对应：poteto 说的 control-ui / control-cli，仓库有自己的验证 skill 就用它（shift：`verify`），没有就读 `~/.claude/plugins/marketplaces/cursor-plugins/cursor-team-kit/skills/<名>/SKILL.md` 照做；`/deslop` 用 `~/.claude/skills/deslop`
