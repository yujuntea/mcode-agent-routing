# mcode-agent-routing

把「三阶段代码审查」从一篇流程文档，变成装完就能用的 MCode 配置。

一套跑在 [MiniMax Code](https://github.com/MiniMax-AI)（MCode）上的多智能体审查路由：
主会话负责想和裁决，轻中量级交内置 `verifier` 一审即终审，重量级按三段式走独立一审与**条件式** L2b 终审——
不是每次必派终审，也不是每次只派一个模型看一眼。

---

## 它解决什么

**一、审查总在同一套盲区里打转。** 写代码的和审代码的如果是同一次上下文，它会觉得「我写的没问题」。
这套流程把审查拆给独立冷启动的角色，每条链内轮换两个一审成员，换轮就换视角。

**二、每次都上终审，成本扛不住。** 全部重量级都走 L2b，慢且贵，大部分案件其实一审就干净。
现在改成**条件式 L2b**：回单 0P0/0P1 且没撞上四类高风险面，就条件豁免闭案；撞上了再进终审。

**三、流程越走越绕，没人记得当前在哪一环。** 规则把每一环的下一跳、配额、闭案条件都写死成状态行；
派下一轮时逐字带上一轮的状态行，链条不断。

---

## 装完你得到什么

| 安装位置 | 内容 |
|---|---|
| `~/.minimax/agents/first-reviewer-a/agent.md` | 独立第一审 A（侧重完整性与异常路径） |
| `~/.minimax/agents/first-reviewer-b/agent.md` | 独立第一审 B（侧重与既有代码/链路的耦合） |
| `~/.minimax/agents/reviewer/agent.md` | L2b 终审（只在命中条件时派发） |
| `~/.minimax/skills/staged-review/` | 审查流程 skill：量级判据、L0 清单、任务书模板、指标口径 |
| `~/.minimax/AGENTS.md` 内标记块 | 全局调度约定（角色路由、派发纪律、状态行与配额、交付注记） |

内置角色 `worker` / `explore` / `verifier` 不打包：前两者没有本地 `agent.md`，`verifier` 的本地 overlay 当前不注入系统提示。
它们的行为纪律随任务书内联，模型在面板里设置。

---

## 一次审查怎么走

先判量级，再走流程：

- **轻中量级（C）**：L0 清单自查 → `verifier` 独立审即终审（P0 或 P1≥3 才升格重量级）。
- **重量级（A）**：进 repo / 交付他人 / 定稿 / 方案级 / 大 diff → L0 清单自查 + 主会话自审 → L1 修复 → L2a 一审。

重量级的四个关键规则：

1. **条件式 L2b**：一审回单 0P0/0P1 **且未命中高风险面四类** → 闭案（A 通道条件豁免；P2 有修复就续跑轻量核对后闭）。
   命中四类或仍有 P0/P1 → 才进 L2b。
2. **高风险面四类**：外部系统线协议 / 跨系统枚举映射 / 权限凭证与数据写 / 生产部署配置。
3. **链内轮换**：同一范围一轮只派一个一审；同一条链内每次新派取上一位新派的反面；
   修复审与 delta 默认 `task_append` 续原审查员，不计轮换位。
4. **配额与收口**：前段 ≤4（一审 / 修复审 / 轮换重审 / 轮换重审 delta），后段 ≤2，L2b 全案 ≤2（全量 1 轮 + 收口 1 轮）。
   双触顶仍有 P0/P1 → 主会话修复 + 自审 + 逐条说明，**升级用户裁决**，不得自行闭案。

细则见 [`skills/staged-review/SKILL.md`](skills/staged-review/SKILL.md)。流程长这样：

```
轻中量级 ── L0 ── verifier（即终审）
重量级   ── L0 ── L2a 一审 ──┬─ 0P0/0P1 且未命中四类 ── 闭案（P2 有修 → 轻量核对）
                             ├─ 0P0/0P1 但命中四类   ── L2b-1
                             └─ 仍有 P0/P1 ── 修复 ── 修复审 ── 轮换重审 ── 轮换重审 delta ── L2b-1
L2b-1 ── 修复 ── delta-1 ──（仍有 P0/P1）── 收口轮（L2b 第 2 轮）
```

（图中省略两条闭案分支：L2b-1 回单 0P0/0P1 且未命中四类 → 闭案；delta 回单 0P0/0P1 → 闭案。）

---

## 四条设计原则

- **模型归属使用者决定**：派发只给 `agent_name`，不传 `model`；换模型只改该 agent 的 `model:` 行。
  不做模型家族核验，不因同源改派或重跑；模型不可用时报告用户，不静默换。
- **状态行是链条的接口**：每份报告末行是 `〔下一跳:…〕`；下一轮任务书逐字带上。
- **顾问是旁挂，不是审查结论**：顾问（Beta）用于拿第二意见；它没有分级、证据、落盘报告，不能替代审查链。
- **诚实交付**：未做 L2b 的交付必须写明「A 通道条件豁免，未派 L2b，证据强度未验证」；不得把条件豁免说成「终审已做」。

---

## 快速开始

需要 MCode 与本机 Python 3（零第三方依赖）。

```bash
git clone https://github.com/yujuntea/mcode-agent-routing.git
cd mcode-agent-routing

# 1. 先看会改哪些文件（不写入）
python3 scripts/install.py --dry-run \
  --model-a "minimax/MiniMax-M4" \
  --model-b "custom_provider:opencode-go/deepseek-v4.1-flash" \
  --model-final "custom_provider:zhipu-ai-coding-plan/glm-5.4"

# 2. 正式安装（模型参数换成你机器上能选到的）
python3 scripts/install.py \
  --model-a "minimax/MiniMax-M4" \
  --model-b "custom_provider:opencode-go/deepseek-v4.1-flash" \
  --model-final "custom_provider:zhipu-ai-coding-plan/glm-5.4"

# 3. 自测（全部在临时目录，不碰真实配置）
python3 test/smoke.py
```

重开一个 MCode 会话后生效。如果合并后 `AGENTS.md` 超过 32KB，脚本会中止并提示（不写入任何文件）——先精简旧规则，或确认接受截断风险后加 `--allow-oversize`。完整步骤、手工安装与回滚见 [`install.md`](install.md)。

**模型标识怎么填**：在面板里给 agent 选好模型后，打开 `~/.minimax/agents/<name>/agent.md` 看 `model:` 行；
内置角色看 `~/.minimax/agents/.builtin/<name>/agent.md`。内置 provider 直接写 `minimax/MiniMax-M4`，
自定义 provider 写 `custom_provider:<provider>/<model>`。

---

## 我现在跑得顺的路由组合（2026-12 快照）

| 位置 | agent_name | 模型 | 推理强度 |
|---|---|---|---|
| 主会话 | — | DeepSeek V4.1 Flash | thinking max |
| 顾问（Beta） | — | MiniMax M4 | max |
| 执行 | `worker` / `explore` | Muse Ember 1.1 | max |
| 轻量审查 | `verifier` | DeepSeek V4.1 Flash | max |
| 一审 A | `first-reviewer-a` | MiniMax M4 | max |
| 一审 B | `first-reviewer-b` | DeepSeek V4.1 Flash | max |
| 终审 L2b | `reviewer` | GLM-5.4 | max |

顾问配置步骤、可替换的备选模型（Kimi K3.1 Pro / GLM-5.4 / M4 等的取舍）与模型 key 写法，见
[`config/README.md`](config/README.md)。

---

## 目录结构

```text
mcode-agent-routing/
├── README.md
├── install.md                 安装指南（含手工安装与回滚）
├── AGENTS.md                  全局调度约定（安装时以标记块并入 ~/.minimax/AGENTS.md）
├── agents/
│   ├── first-reviewer-a/agent.md
│   ├── first-reviewer-b/agent.md
│   └── reviewer/agent.md
├── skills/staged-review/      流程 skill（SKILL.md + references/）
├── config/README.md           顾问模式与路由组合示例
├── scripts/install.py         零依赖安装脚本（幂等 / 备份 / dry-run）
└── test/smoke.py              零依赖自测（临时目录）
```

---

## 与 zcode-agent-routing 的关系

同一套调度约定按 MCode 运行时适配而来（[zcode-agent-routing](https://github.com/yujuntea/zcode-agent-routing)）。
区别：

- **纯文件方案**：MCode 侧没有移植 hook 与外部闸门；状态行与配额由主会话自核，派审查前必须自己打开上一份报告读末行状态行。
- **角色目录不同**：MCode 是 `~/.minimax/agents/<name>/agent.md`；模型字段是 `model:`，推理强度是顶层 `effort: max`。
- **续跑用 `task_append`**：带原 `task_id` 续跑原审查员，不重派新 agent。
- **派发不传 `model`**：角色与模型解耦，换模型只改该 agent 的 `model:` 配置。

---

## 诚实边界

- **32KB 硬上限**：MCode 的 `~/.minimax/AGENTS.md` 有约 32KB 上限。本项目 AGENTS.md 约 21KB
  （按当前版本，现有 `~/.minimax/AGENTS.md` 超过约 11,254 字节即会触发中止，先 `wc -c` 量一下）。
  如果全局规则已经很长，合并前先看 `--dry-run`，必要时删掉重复的旧章节再装
  （合并结果超 32KB 时安装脚本默认中止、不写任何文件；确认接受截断风险才加 `--allow-oversize`）。
- **条件豁免不是「终审过了」**：未命中四类时没有做 L2b，交付注记必须写明「证据强度未验证」；
  另有抽样机制：每 5 个豁免案抽 1 次 `reviewer` 做 L2b 定向复核。
- **合规靠人守**：没有闸门时，规则再全也挡不住人为跳步。这套东西是把默认路径写成文件，不是自动机。
- **示例组合会过期**：模型与套餐变化很快，`config/README.md` 只是 2026-12 的快照。

## License

[MIT](LICENSE)
