# pstack 的 Claude 档位上限

跑 `/pstack:*` 时，poteto-mode「按任务升降档」的结果受下面上限约束（成本是用户实测的相对值）：

- Fable 5.2：常用 `medium` / `high`，按需切换（两者差距不大）。`xhigh` 成本约 2.5 倍，只给极难任务（跨模块设计、迁移 / RLS / 权限、并发、原因不明的 bug），并在汇报里写明理由。`max` 约 8 倍，不用，除非用户点名。poteto-mode「最难的改动升一档」对 Fable 也受此限。
- Opus 5.5：上限 `xhigh`（2026-11-18 用户放开；模型表里写 `opus xhigh` 的角色就用 xhigh）。`max` 不用，除非用户点名。主线程的档位仍由用户切，不自己升。

## 不升降档的角色（2026-12-02 用户定）

- `inherit-parent` / `auto` 的角色：不传 `model`，也不传 `effort`，就跟主会话的模型和档位跑，不套 poteto-mode「判断降一档、例行降两档、最难升一档」。
- `judgment and prose`：固定 Fable 5.2 `high`，每次都传 `model: "fable"`、`effort: "high"`。`pstack-models.md` 这一行就算用户对每个任务点名了 Fable，poteto-mode「Fable 只在面板里用」的限制不适用；也不做「判断降一档」或「最难升一档」。
