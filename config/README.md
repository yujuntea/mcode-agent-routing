# 路由组合与顾问配置（示例）

本目录不放可执行配置，只记录「2026-12 实读」的组合与设置路径，方便照着选模型。
模型与套餐会变，下面只是起点——换成你机器上能选到的模型即可。

## 顾问模式（Advisor，Beta）

顾问是主会话旁边挂的第二意见：主会话把当前对话交给顾问模型，拿回一段建议，用于发现「我可能没想到的方向」。

配置方式（面板）：

1. 打开 **设置 → 顾问（Beta）**，启用顾问；
2. 选择顾问模型（例如 MiniMax M4），推理强度拉满；
3. 或在输入框旁的模型菜单里切到「顾问」。

核对是否生效：

- 配置上：`~/.minimax/config.yaml` 中可见 `defaultAdvisor.enabled`、`advisor.mode` 等字段（不同版本字段名可能略有差异，以面板显示为准）。
- 运行上：主会话调用顾问后，看该会话目录下的 `llm-call.json` 的 `model` / `provider` 字段，确认实际用的模型。

**红线：顾问不替代审查链。** 顾问产出只是一段建议，没有 P0/P1/P2 分级、没有证据要求、没有落盘报告和状态行。不能把顾问建议当成审查结论，也不能写进任务书或交付注记当成「已核验」。

## 本机跑得顺的组合（2026-12 快照）

| 位置 | agent_name | 模型（通道） | 推理强度 | 说明 |
|---|---|---|---|---|
| 主会话 | —（默认模型） | DeepSeek V4.1 Flash | thinking max | 规划、拆分、裁决、编排 |
| 顾问 | 顾问（Beta） | MiniMax M4（minimax） | max | 过程旁挂；主会话用 Flash 时配 M4 很顺 |
| 执行 | `worker` / `explore` | Muse Ember 1.1 | max | 内置角色，面板设模型 |
| 轻量审查 | `verifier` | DeepSeek V4.1 Flash | max | 内置角色，轻中量级一审即终审，无 write |
| 一审 A | `first-reviewer-a` | MiniMax M4 | max | 本仓库模板；侧重完整性与异常路径 |
| 一审 B | `first-reviewer-b` | DeepSeek V4.1 Flash | max | 本仓库模板；侧重与既有代码/链路的耦合 |
| 终审（L2b） | `reviewer` | GLM-5.4（智谱 Coding Plan） | max | 本仓库模板；仅命中条件时派发 |

> 通道名只是本机写法（例如 `opencode-go` 是本机的自定义聚合 provider，写入 `model:` 时要带 `custom_provider:` 前缀）。**仓库不含任何密钥、地址或你本机的 provider ID**；文中 `opencode-go` / `zhipu-ai-coding-plan` 是作者 2026-12 的写法，请替换成你自己的。
>
> 2026-12-19 复核：`config.yaml` 中 `defaultModel: custom_provider:opencode-go/deepseek-v4.1-flash`（thinking）、`defaultAdvisor.enabled: true` / `advisor.mode: tool` / 顾问模型 `minimax/MiniMax-M4`（effort max）；内置 `verifier` = `opencode-go/deepseek-v4.1-flash`，`worker` / `explore` = `opencode-go/muse-ember-1.1`，均为 effort max。

## 可替换的备选（来自「M4 一周实测」）

- **主会话**：DeepSeek V4.1 Flash / Muse Ember 1.1 / MiniMax M4（high–max）。M4 当主会话需要盯着，第一稿容易误判、要复核。
- **执行层**：Muse Ember 1.1、DeepSeek V4.1 Flash、M4 medium、M3.1 Flash。
- **审查层**：Kimi K3.1 Pro max（效果最好但慢、额度少）、M4 max、GLM-5.4 max（偏慢）、DeepSeek V4.1 Flash（均衡）。
- **顾问**：主会话用 Flash 时配 M4，是很顺的一组。

## 模型标识怎么写

`agent.md` frontmatter 的 `model:` 一行就是「谁来做这个角色」：

- **内置 provider**：`minimax/MiniMax-M4` 这种 `<provider>/<model>` 直写（以你面板里能选到的为准）；
- **自定义 provider**：`custom_provider:<provider>/<model>`，例如 `custom_provider:zhipu-ai-coding-plan/glm-5.4`。

示例（把本机组合写进三个模板后）：

```yaml
# agents/first-reviewer-a/agent.md（内置 provider 写法；自定义通道写 custom_provider:<你的provider>/MiniMax-M4）
model: "minimax/MiniMax-M4"

# agents/first-reviewer-b/agent.md
model: "custom_provider:opencode-go/deepseek-v4.1-flash"

# agents/reviewer/agent.md
model: "custom_provider:zhipu-ai-coding-plan/glm-5.4"
```

> 以上只示格式：本机的 `first-reviewer-a` 走自定义通道，写成 `custom_provider:<provider>/MiniMax-M4`；如果你走内置 minimax 通道，则是 `minimax/MiniMax-M4`。

不知道确切 key 时：在面板里给某个 agent 选好模型，再打开 `~/.minimax/agents/<name>/agent.md` 看 `model:` 行；内置角色看 `~/.minimax/agents/.builtin/<name>/agent.md`。

## 几个约定

- **换模型只改 `model:` 一行**，不改名、不改 `AGENTS.md`、不重跑已有审查；模板里的 `x-mavis.contextWindow`（一审默认 600000 / 终审 512000）请按所选模型的上下文上限同步调整。
- **派发时只传 `agent_name`，不传 `model`**——运行时用该 agent 自身配置；模型归属使用者决定，流程不做模型家族核验。
- **内置角色（`worker` / `explore` / `verifier`）不打包在本仓库**：前三者没有本地 `agent.md`，`verifier` 的本地 overlay 当前不注入系统提示；它们的行为纪律随任务书内联，模型在面板或 `.builtin/` 配置。
- 可用 `subagent.maxConcurrentPerSession` 调整同会话子智能体并发（本机为 7）。
