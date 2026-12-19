#!/usr/bin/env python3
"""把 MCode 三阶段审查体系装进一个 MiniMax Code 数据目录。

做三件事（默认数据目录 ~/.minimax）：
  1. 复制三个审查角色模板到 <data>/agents/<name>/agent.md（可顺手替换模型占位符）
  2. 复制 staged-review skill 到 <data>/skills/staged-review/
  3. 把 AGENTS.md 以标记块（mcode-agent-routing:begin / end）并入 <data>/AGENTS.md

幂等：角色与 skill 文件内容相同则跳过，不同则默认跳过并提示，加 --force 才先备份再覆盖；
AGENTS.md 按标记块自动并入 / 原位更新，改动已有文件前自动备份；合并后超过 32KB 默认中止
（--allow-oversize 可强制继续，但末尾会被截断）。
不改动任何其它文件。dry-run 不写入。

用法：
  python3 scripts/install.py --dry-run
  python3 scripts/install.py --model-a "minimax/MiniMax-M4" \
      --model-b "opencode-go/deepseek-v4.1-flash" \
      --model-final "zhipu-ai-coding-plan/glm-5.4"
"""

import argparse
import datetime
import pathlib
import re
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
BEGIN = "<!-- mcode-agent-routing:begin -->"
END = "<!-- mcode-agent-routing:end -->"
AGENTS_LIMIT = 32 * 1024
AGENT_MODEL_FLAG = {
    "first-reviewer-a": ("--model-a", "<model-a>"),
    "first-reviewer-b": ("--model-b", "<model-b>"),
    "reviewer": ("--model-final", "<model-final>"),
}
MODEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/@-]*$")


def validate_model(flag, value):
    if not value or not MODEL_RE.match(value) or "/" not in value:
        raise SystemExit(
            f"错误：{flag} 的值 {value!r} 不合法。"
            "模型标识应形如 <provider>/<model>（如 minimax/MiniMax-M4，"
            "自定义 provider 用 custom_provider:<provider>/<model>），且不含空白。"
        )


def replace_model(text, model):
    lines = text.splitlines()
    out, replaced = [], False
    for ln in lines:
        if re.match(r"^model\s*:", ln):
            out.append(f'model: "{model}"' if model else ln)
            replaced = True
        else:
            out.append(ln)
    if not replaced:
        raise SystemExit("错误：角色模板缺少 model: 行，模板可能已损坏")
    return "\n".join(out).rstrip() + "\n"


def build_merged_agents(existing, block):
    """把 block 合并进 existing：已有标记块则原位替换，否则追加到末尾。"""
    if BEGIN in existing or END in existing:
        if existing.count(BEGIN) != 1 or existing.count(END) != 1:
            raise SystemExit("错误：AGENTS.md 中的 mcode-agent-routing 标记块不完整或重复，先手工修好再装")
        i = existing.index(BEGIN)
        j = existing.index(END)
        if j < i:
            raise SystemExit("错误：AGENTS.md 中的标记块结束标记在开始标记之前，先手工修好再装")
        merged = existing[:i] + block + existing[j + len(END):]
        if not merged.endswith("\n"):
            merged += "\n"
    else:
        if existing.strip():
            merged = existing.rstrip("\n") + "\n\n" + block + "\n"
        else:
            merged = block + "\n"
    return merged


def main(argv=None):
    ap = argparse.ArgumentParser(description="安装 MCode 三阶段审查体系（默认 ~/.minimax）")
    ap.add_argument("--data-dir", default="~/.minimax", help="MiniMax Code 数据目录（默认 ~/.minimax）")
    ap.add_argument("--dry-run", action="store_true", help="只打印计划，不写入任何文件")
    ap.add_argument("--force", action="store_true", help="内容不同时先备份到 _backup/ 再覆盖")
    ap.add_argument("--allow-oversize", action="store_true", help="合并后 AGENTS.md 超过 32KB 时仍继续（默认中止，避免末尾规则被截断）")
    ap.add_argument("--model-a", help="first-reviewer-a 的 model（覆盖占位符）")
    ap.add_argument("--model-b", help="first-reviewer-b 的 model（覆盖占位符）")
    ap.add_argument("--model-final", help="reviewer 的 model（覆盖占位符）")
    args = ap.parse_args(argv)

    models = {}
    for name, (flag, _ph) in AGENT_MODEL_FLAG.items():
        value = {"--model-a": args.model_a, "--model-b": args.model_b, "--model-final": args.model_final}[flag]
        if value:
            validate_model(flag, value)
            models[name] = value

    data_dir = pathlib.Path(args.data_dir).expanduser()
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    base_backup = data_dir / "_backup" / f"mcode-agent-routing-{stamp}"
    backup_root, suffix = base_backup, 1
    while backup_root.exists():
        backup_root = base_backup.with_name(f"{base_backup.name}-{suffix}")
        suffix += 1

    stats = {"create": 0, "overwrite": 0, "same": 0, "skip": 0}
    placeholders = []
    conflicts = []
    backups = []

    def backup_existing(dest):
        rel = dest.relative_to(data_dir)
        target = backup_root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(dest, target)
        backups.append(target)

    def install_file(rel, content):
        dest = data_dir / rel
        label = rel.as_posix()
        if not dest.exists():
            if not args.dry_run:
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(content)
            stats["create"] += 1
            print(f"{'[dry-run] 将创建' if args.dry_run else '创建'}  {label}")
            return
        old = dest.read_bytes()
        if old == content:
            stats["same"] += 1
            print(f"相同  {label}")
            return
        if args.force:
            if not args.dry_run:
                backup_existing(dest)
                dest.write_bytes(content)
            stats["overwrite"] += 1
            print(f"{'[dry-run] 将覆盖' if args.dry_run else '覆盖'}  {label}（旧文件备份到 _backup/）")
        else:
            stats["skip"] += 1
            conflicts.append(label)
            print(f"跳过  {label}（已存在且内容不同；确认要更新请加 --force）")

    # 先把所有待安装内容与 AGENTS.md 合并结果算好；校验失败则一个文件都不写
    agent_contents = []
    for name in AGENT_MODEL_FLAG:
        src = ROOT / "agents" / name / "agent.md"
        if not src.is_file():
            raise SystemExit(f"错误：缺少模板 {src}")
        text = src.read_text(encoding="utf-8")
        text = replace_model(text, models.get(name))
        if "your-provider" in text or re.search(r"<model-(a|b|final)>", text):
            placeholders.append(f"agents/{name}/agent.md")
        agent_contents.append((pathlib.Path("agents") / name / "agent.md", text.encode("utf-8")))

    skill_root = ROOT / "skills" / "staged-review"
    skill_files = sorted(p for p in skill_root.rglob("*") if p.is_file())
    if not skill_files:
        raise SystemExit(f"错误：{skill_root} 下没有找到 skill 文件")
    skill_ops = [
        (pathlib.Path("skills") / p.relative_to(ROOT / "skills"), p.read_bytes())
        for p in skill_files
    ]

    agents_src = (ROOT / "AGENTS.md").read_text(encoding="utf-8").rstrip("\n")
    block = BEGIN + "\n" + agents_src + "\n" + END
    agents_dest = data_dir / "AGENTS.md"
    existing = agents_dest.read_text(encoding="utf-8") if agents_dest.exists() else ""
    merged = build_merged_agents(existing, block)

    print(f"数据目录：{data_dir}")
    if args.dry_run:
        print("模式：dry-run（不写入任何文件）")

    # 32KB 硬上限检查放在最前：超限直接中止，一个文件都不写
    merged_bytes = len(merged.encode("utf-8"))
    if merged_bytes > AGENTS_LIMIT:
        print(f"⚠ 合并后 AGENTS.md 约 {merged_bytes} 字节，超过 32KB（{AGENTS_LIMIT}B）硬上限，末尾内容会被截断。")
        if not args.allow_oversize:
            print("已中止：没有写入任何文件。先精简旧 AGENTS.md（删掉重复的旧三阶段审查章节），或确认接受风险后加 --allow-oversize。")
            return 2
        print("⚠ --allow-oversize：继续写入（注意截断风险）。")

    # 1. 角色模板 + 2. staged-review skill
    for rel, content in agent_contents + skill_ops:
        install_file(rel, content)

    # 3. AGENTS.md 标记块合并：无标记则追加；有标记则原位更新；改动已有文件前自动备份
    if existing == merged:
        print("相同  AGENTS.md")
        stats["same"] += 1
    elif not existing:
        if not args.dry_run:
            data_dir.mkdir(parents=True, exist_ok=True)
            agents_dest.write_text(merged, encoding="utf-8")
        stats["create"] += 1
        print(f"{'[dry-run] 将创建' if args.dry_run else '创建'}  AGENTS.md（含标记块）")
    else:
        if not args.dry_run:
            backup_existing(agents_dest)
            agents_dest.write_text(merged, encoding="utf-8")
        stats["overwrite"] += 1
        print(f"{'[dry-run] 将更新' if args.dry_run else '更新'}  AGENTS.md（标记块；旧文件备份到 _backup/）")

    if placeholders:
        print("⚠ 以下角色仍带模型占位符，装完还跑不起来；用 --model-a/--model-b/--model-final 重装，或手工改 model: 行：")
        for item in placeholders:
            print(f"  - {item}")

    print(
        f"完成：新建 {stats['create']}，覆盖 {stats['overwrite']}，"
        f"相同 {stats['same']}，跳过 {stats['skip']}。"
        + ("（dry-run 未写入）" if args.dry_run else "")
    )
    if backups and not args.dry_run:
        print(f"备份目录：{backup_root}")
    if conflicts:
        print("有冲突被跳过：" + "、".join(conflicts) + "（加 --force 可备份后覆盖）")
    if not args.dry_run:
        print("提示：重开一个 MCode 会话后生效；派发审查角色时只传 agent_name，不传 model。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
