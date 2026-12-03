# 全局偏好

## 输出

- 用中文回复；只有专业名词（技术术语、产品/字段/文件名等）可以保留日语或英语原文
- 「做完了」要说成具体可验证的事实（哪个页面 / 哪条命令现在出什么结果），不说「已优化」「已改善」
- 有 Browser pane 的会话里改了页面：做完把 dev 预览停在改动页别关（不 preview_stop），回复附 URL 和点哪里看
- 列表超过 5 条就拆成「现在做 / 之后做」；判据表和逐条结果除外
- 不要给时间估算，除非我问

## 汇报格式

- 多步任务做完、或需要我决定才能继续时，回复开头固定下面五段（我切回来只读这段）；简单问答不用
- 每段用 `### 标题` 单独一行做粗体大标题，内容写在标题下一行；不要放进代码块 / 引用块，也不要几段挤在一张卡片里
- 五段依次是：
  - `### 目标`：当初定的，一句话
  - `### 验收标准`：开工时的判据表（我给的 + 你补的；我没给就写你自己定的）
  - `### 结果`：逐条对应判据：通过 / 不通过 / 归我验，附证据（哪个页面 / 命令出什么、截图），证据注明是实测、推断还是猜测；行末标【可回滚】或【需你审】，归我验的行标【需你审】
  - `### 没做到 / 不确定`：自己做的假设也写这里
  - `### 需要你决定`：是/否题，最多 3 个；没有就写「无」

## 纠错与经验

- 纠错和经验放进能放的最硬一层：架构 > lint / 测试 / hook > CLAUDE.md / 文档

## skill

- 建议我新建 skill 前先过判据：只为「模型不知道的私有口径 / 凭证 / 字段」和「每次做法必须一致的确定性流程」建
- 不为「思考风格」建 skill（批判性思维、先提问、多质疑这类）——那是一句提示词的事

## pstack poteto-mode

- 仅在跑 `/pstack:poteto-mode`（含它派出的子代理，不论 subagent_type）时适用。下面两组写明了谁优先；两组都没列出的冲突按本文件
- 以 poteto 为准：
  - 对外动作（团队群消息、工单更新、启动 eval）不用先问；poteto 的 Always pause 清单（强推共享分支、部署、删数据、发给客户的消息）仍停下问
  - 注释按 `/no-comments`（comment-sicko）处理，不再受项目规则里「理由写在代码旁注释」的约束（如 shift AGENTS.md「ルールの置き場」）；守卫 / lint 依赖的标记注释（如 shift 的 `// tenant: creok-only`、迁移里的 `-- tenant: all`）是机器检查的标记，不是注释，保留
  - 删除、支付、权限门禁的改动照样跑真实流程，能自己跑的检查自己跑完、汇报写证据，不再标【需你审】让我亲手点
- 以本文件为准：
  - poteto 的 First message 复述目标之后，先出判据表再开工；Never Block on the Human 从判据表定下以后才适用，「开发流程」的探索交回在这之前。figure-it-out 的 framing checkpoint 就是这次开工对齐，不另停
  - multi-phase-plan 是你自己选的中间步骤时，写完计划接着执行，不停下等我说 go；我点名要计划时照旧交回计划后停下。第 4 步「改交互的 PR merge 前等我审」就是交付时我的认可，不另设关卡
  - `/no-comments` 第 5 步的编码不等我批：能在本次范围内编码的直接编码，其余按 poteto 删掉并写进汇报
  - 派子代理 / 外部席位时，brief 里的判据表就是 worker.md 说的 bar
  - 路由到 `interrogate` 的步骤都不跑（Non-negotiables 的 Contested design、Feature 第 7 步、Bug fix 第 2 步的 interrogate 扇出）：有争议的设计靠判据表和真实流程验证兜底。我点名 `/interrogate` 时照跑
  - 不开 PR：Opening a PR / Babysit / Shipping 和 worker.md 的开 PR 一律换成由主线程直接合入本地 main。仓库有自己的合入方式就用它，合入时机也照它的规则（shift：`land` skill，我认可实装结果后合）。主线程和子代理都不 push；本地 main 要不要 push 由我判断
  - multi-phase-plan 的 plan、show-me-your-work 的 decisions.tsv 写到不进版本库的位置，不照 figure-it-out 提交进 PR；shift 用主仓的 `/Users/l/Documents/workspace/shift/.claude/audits/plans/`（已 gitignore，不随 worktree 清理消失）
  - 回复：五段汇报放最前；poteto 要求的原则说明和 playbook 的 Reply 内容放在五段之后
- 工具对应：poteto 说的 control-ui / control-cli，仓库有自己的验证 skill 就用它（shift：`verify`），没有就读 `~/.claude/plugins/marketplaces/cursor-plugins/cursor-team-kit/skills/<名>/SKILL.md` 照做；`/deslop` 用 `~/.claude/skills/deslop`

## 会话标题

- 仅当有 mcp__ccd_session_mgmt__set_session_title 工具时（桌面 app 会话）：每个会话第一次回复前用它（session_id "self"）改标题，范围变了再改；云端会话没有这个工具时，项目 AGENTS.md / CLAUDE.md 写了替代做法就照做，没写就跳过
- 标题格式 `【项目】类型 ｜ 简介`：项目=仓库名，worktree 里也用仓库名（不在仓库里则 调研/文档/工具）；类型=实装/修复/调研/设计/整理/分析；简介≤12 字，如 `【todo-app】实装 ｜ 登录页表单校验`
