# pstack 规则按需加载

`~/.claude/rules/pstack-*.md`（角色模型表、档位上限、外部席位、改 UI 的口径、poteto-mode 的优先顺序）只在跑 `/pstack:*` 时适用，本机会话开头不加载；开跑时 hook 把它们注入上下文，开头是「pstack 规则已注入」。跑 `/pstack:*`（含它派出的子代理）而上下文里没有这段时，先把这几个文件读一遍再开工。
