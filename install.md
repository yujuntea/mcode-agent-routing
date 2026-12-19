# 安装指南

> 目标：让三阶段审查在你的 MCode 上跑起来。全程约 10 分钟，每一步都能自己验证。
> 脚本是纯文件安装：不需要管理员权限，不动数据库、会话、凭据。

前置：装了 MCode；有终端；心里有数你的模型池里谁适合一审、谁适合终审（见 [`config/README.md`](config/README.md)）。
**包里的 `model:` 全是占位符（`<your-provider>/<model-a>` 这种），原样复制跑不起来**——安装时用 `--model-a` / `--model-b` / `--model-final` 替换，或装完手工改。

## 第一步：看安装计划（不写任何文件）

```bash
cd mcode-agent-routing
python3 scripts/install.py --dry-run \
  --model-a "minimax/MiniMax-M4" \
  --model-b "custom_provider:opencode-go/deepseek-v4.1-flash" \
  --model-final "custom_provider:zhipu-ai-coding-plan/glm-5.4"
```

模型标识格式：

- 内置 provider：`<provider>/<model>`，如 `minimax/MiniMax-M4`；
- 自定义 provider：`custom_provider:<provider>/<model>`，如 `custom_provider:zhipu-ai-coding-plan/glm-5.4`。

不知道确切 key？在面板里给某角色选好模型，打开 `~/.minimax/agents/<name>/agent.md` 看 `model:` 行（内置角色看 `~/.minimax/agents/.builtin/<name>/agent.md`）。
上面的三个模型只是本机 2026-12 的快照，**换成你机器上能选到的**。

**看输出里有没有这两条警告**：

- `合并后 AGENTS.md 约 N 字节，超过 32KB…`：说明你的全局规则太长。**默认会中止安装且不写任何文件**（退出码 2）；先按下面「关于 32KB 上限」精简，或确认接受截断风险后加 `--allow-oversize`；
- `以下角色仍带模型占位符…`：说明某个 `--model-*` 没传，装完还得补。

## 第二步：正式安装

```bash
python3 scripts/install.py \
  --model-a "minimax/MiniMax-M4" \
  --model-b "custom_provider:opencode-go/deepseek-v4.1-flash" \
  --model-final "custom_provider:zhipu-ai-coding-plan/glm-5.4"
```

脚本做三件事（全部在 `~/.minimax/` 下；可用 `--data-dir` 换目录）：

| 动作 | 目标 | 冲突时 |
|---|---|---|
| 复制 3 个审查角色 | `~/.minimax/agents/<name>/agent.md` | 内容相同跳过；不同则默认跳过，`--force` 先备份再覆盖 |
| 复制 staged-review skill | `~/.minimax/skills/staged-review/` | 同上 |
| 并入全局调度约定 | `~/.minimax/AGENTS.md` 的标记块 | 无标记则追加；有标记则原位更新；改动已有文件前**自动备份**到 `~/.minimax/_backup/mcode-agent-routing-<时间戳>/` |

幂等：原样再跑一遍，所有文件都是「相同」，不会产生新备份。

> 模板默认带 `x-mavis.contextWindow`（一审 600000 / 终审 512000）；换模型时请按所选模型的上下文上限同步调整。

**怎么确认装好了**（在终端看）：

```bash
ls ~/.minimax/agents/first-reviewer-a/agent.md ~/.minimax/agents/first-reviewer-b/agent.md ~/.minimax/agents/reviewer/agent.md
ls ~/.minimax/skills/staged-review/SKILL.md
grep -n "mcode-agent-routing:begin" ~/.minimax/AGENTS.md
```

## 第三步：重开会话，验证角色生效

1. **重开一个 MCode 会话**（改角色定义与全局规则要新会话才生效）。
2. 派 `first-reviewer-a` 审一小段文字，例如：`用 first-reviewer-a 审一下这段改写`。
   它应该回一份带 P0/P1/P2 分级的报告、写一份报告文件到 `~/.minimax/review-reports/`，并在末行给出 `〔下一跳:…〕` 状态行。
3. 核对**这个子会话实际用的模型**是不是你填的那个：找到该子会话目录下的 `llm-call.json`，看 `model` / `provider` 字段。
   如果与 `~/.minimax/agents/first-reviewer-a/agent.md` 的 `model:` 不一致，先检查模型 key 是否写对。
4. 可选：跑一遍项目自测（只用临时目录，不碰你的真实配置）：

```bash
python3 test/smoke.py
```

## 第四步：配置内置角色与顾问

本仓库只打包了三个**自定义**审查角色。其余角色在 MCode 面板里配模型：

| 角色 | 在哪配 | 本机组合（2026-12） |
|---|---|---|
| `worker` / `explore` | 面板 → Agents（或 `.builtin/<name>/agent.md`） | Muse Ember 1.1，max |
| `verifier` | 面板 → Agents（本地 overlay 不注入系统提示） | DeepSeek V4.1 Flash，max |
| 顾问（Beta） | 设置 → 顾问（Beta） | MiniMax M4，max |

- `verifier` 是内置角色，**往 `~/.minimax/agents/verifier/agent.md` 写纪律等于没写**（当前运行时不注入系统提示）；
  它的审查纪律靠任务书内联，项目里的 `skills/staged-review/references/task-templates.md` 已经带好内联块。
- 顾问（Advisor）配置步骤与核对方式见 [`config/README.md`](config/README.md)。
  **顾问不替代审查链**：它没有分级、证据、报告和状态行，也不能当「已核验」写进任务书。

## 第五步：手工安装（不想跑脚本时）

等价操作：

```bash
mkdir -p ~/.minimax/agents/first-reviewer-a ~/.minimax/agents/first-reviewer-b ~/.minimax/agents/reviewer ~/.minimax/skills
cp agents/first-reviewer-a/agent.md ~/.minimax/agents/first-reviewer-a/agent.md
cp agents/first-reviewer-b/agent.md ~/.minimax/agents/first-reviewer-b/agent.md
cp agents/reviewer/agent.md ~/.minimax/agents/reviewer/agent.md
cp -R skills/staged-review ~/.minimax/skills/
```

然后把三个 agent.md 里的 `model:` 占位符改成你的模型标识；再把仓库 `AGENTS.md` 全文追加到
`~/.minimax/AGENTS.md` 末尾，前后加上：

```markdown
<!-- mcode-agent-routing:begin -->
（AGENTS.md 全文）
<!-- mcode-agent-routing:end -->
```

手工改 `AGENTS.md` 前记得先备份一份。

## 关于 32KB 上限

`~/.minimax/AGENTS.md` 会自动注入所有会话（含 task 子会话），**硬上限约 32KB**；超出时文件末尾内容（通常是后面的章节）会被截断。
本项目的 `AGENTS.md` 约 21KB，所以：

- 全新环境：直接装；
- 已经有很长的全局规则：先看 `--dry-run` 的合并大小与警告。若超限，**先把旧规则里重复的三阶段审查章节删掉，或把旧章节替换成这个标记块**；
- 装完用 `wc -c ~/.minimax/AGENTS.md` 确认字节数在 32KB 以内。
- 合并结果超过 32KB 时，安装脚本**默认中止（退出码 2，不写任何文件）**；确认接受截断风险才加 `--allow-oversize` 强制继续。
- 量化门槛（按当前版本）：项目 `AGENTS.md` 21,446B，全新合并后 21,514B，上限 32,768B——你现有的 `~/.minimax/AGENTS.md` **超过约 11,254 字节（约 11KB）** 就会触发中止；先 `wc -c ~/.minimax/AGENTS.md` 量一下。

## 更新与回滚

- **更新**：`git pull` 后重跑 `install.py`。`AGENTS.md` 的标记块会自动更新并备份旧版；
  角色模板与 skill 文件内容有变时默认跳过，确认覆盖加 `--force`（先备份再覆盖）。
- **回滚**：从最近一次 `~/.minimax/_backup/mcode-agent-routing-<时间戳>/` 把文件拷回原位；
  如没有备份，删除 `~/.minimax/agents/` 下三个角色目录与 `~/.minimax/skills/staged-review/`，
  并删掉 `~/.minimax/AGENTS.md` 中 `mcode-agent-routing:begin` 到 `end` 的整段。

## 常见问题

- **角色看不到 / 不生效**：重开会话；确认文件在 `~/.minimax/agents/<name>/agent.md` 且文件名是 `agent.md`。
- **报告落盘失败**：检查三个角色 frontmatter 的 `tools:` 是否包含 `write`（模板已带）。
- **模型不可用**：把该 agent 的 `model:` 换成可用模型；流程规定「不静默换模型」，模型不可用要向使用者报告。
- **为什么没有 hook 闸门**：MCode 侧是纯文件方案，没有移植 hook；状态行与配额由主会话自核（派审查前自己打开上一份报告读末行状态行）。
- **之前装过占位符版本，带 `--model-*` 重装提示跳过？** 已存在文件内容不同，默认跳过；加 `--force` 重装（会先备份旧文件），或手工改 `model:` 行。
- **改了 `AGENTS.md` 不生效**：重开会话；并确认没超过 32KB。
