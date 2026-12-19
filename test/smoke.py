#!/usr/bin/env python3
"""零依赖自测：验证角色模板、skill 文件与安装脚本的行为。

安装写入与测试写入均发生在系统临时目录，不触碰真实 MCode 数据目录（已禁用字节码缓存）。
跑法：
    python3 test/smoke.py
全绿退出码 0；任何一项失败退出码 1。
"""

import contextlib
import importlib.util
import io
import pathlib
import re
import shutil
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
TMP = pathlib.Path(tempfile.mkdtemp(prefix="mcr-smoke-"))
PASS, FAIL = [], []

AGENTS = {
    "first-reviewer-a": "<model-a>",
    "first-reviewer-b": "<model-b>",
    "reviewer": "<model-final>",
}
MODEL_ARGS = [
    "--model-a", "minimax/MiniMax-M4",
    "--model-b", "opencode-go/deepseek-v4.1-flash",
    "--model-final", "zhipu-ai-coding-plan/glm-5.4",
]


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("  ✓ " if cond else "  ✗ ") + name + (f"  [{detail}]" if detail and not cond else ""))


def load_installer():
    spec = importlib.util.spec_from_file_location("mcr_install", ROOT / "scripts" / "install.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


INSTALL = load_installer()


def run_install(args):
    buf = io.StringIO()
    code = 0
    with contextlib.redirect_stdout(buf):
        try:
            result = INSTALL.main(args)
            code = result if isinstance(result, int) else 0
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else 1
            if isinstance(exc.code, str):
                buf.write(exc.code)
    return code, buf.getvalue()


def read(path):
    return pathlib.Path(path).read_text(encoding="utf-8")


def frontmatter(text):
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    return m.group(1) if m else ""


def backup_dirs(data_dir):
    b = pathlib.Path(data_dir) / "_backup"
    return sorted(b.iterdir()) if b.is_dir() else []


def main():
    print("\n[1] 角色模板 frontmatter 校验")
    for name, ph in AGENTS.items():
        p = ROOT / "agents" / name / "agent.md"
        check(f"{name}: 文件存在", p.is_file())
        text = read(p)
        fm = frontmatter(text)
        check(f"{name}: name 与目录一致", re.search(rf"^name: {re.escape(name)}$", fm, re.M) is not None)
        check(f"{name}: model 是占位符", f"model: \"<your-provider>/{ph}\"" in fm)
        check(f"{name}: effort: max", re.search(r"^effort: max$", fm, re.M) is not None)
        for tool in ("read", "grep", "glob", "bash", "web_fetch", "write"):
            check(f"{name}: tools 含 {tool}", re.search(rf"^  - {tool}$", fm, re.M) is not None)
        check(f"{name}: 有 contextWindow", re.search(r"^  contextWindow: [0-9]+$", fm, re.M) is not None)
        check(f"{name}: 无 avatar", "avatar:" not in fm)

    print("\n[2] skill 与全局规则文件齐全、口径为现行版")
    for rel in ("SKILL.md", "references/l0-checklists.md", "references/metrics.md", "references/task-templates.md"):
        check(f"skills/staged-review/{rel} 存在", (ROOT / "skills" / "staged-review" / rel).is_file())
    for rel in ("README.md", "install.md", "config/README.md", "LICENSE"):
        check(f"{rel} 存在", (ROOT / rel).is_file())
    check("LICENSE 为 MIT", "MIT License" in read(ROOT / "LICENSE"))
    readme_text = read(ROOT / "README.md")
    check("README 引用 install.md 与 config/README.md", "install.md" in readme_text and "config/README.md" in readme_text)
    skill_text = read(ROOT / "skills" / "staged-review" / "SKILL.md")
    check("SKILL.md 含条件式 L2b 闭案口径", "未命中高风险面四类" in skill_text)
    agents_text = read(ROOT / "AGENTS.md")
    check("AGENTS.md 写「只给 agent_name，不传 model」", "只给 `agent_name`，不传 `model`" in agents_text)
    check("AGENTS.md 写「不做模型家族核验」", "不做模型家族核验" in agents_text)
    check("AGENTS.md 不含旧的「必须显式传 model」口径", "必须显式传 model" not in agents_text and "同时显式指定 model" not in agents_text)
    check("AGENTS.md 不含个人 Git 分支红线", "严禁从 develop" not in agents_text)

    print("\n[3] dry-run 不写任何文件")
    d_dry = TMP / "dry"
    code, out = run_install(["--data-dir", str(d_dry), "--dry-run"] + MODEL_ARGS)
    check("dry-run 退出码 0", code == 0, f"code={code}")
    check("dry-run 不创建数据目录", not d_dry.exists())
    check("dry-run 输出标注 dry-run", "dry-run" in out)

    print("\n[4] 首次安装：角色 / skill / AGENTS 标记块 / 模型替换")
    d1 = TMP / "fresh"
    code, out = run_install(["--data-dir", str(d1)] + MODEL_ARGS)
    check("安装退出码 0", code == 0, f"code={code} out={out[:120]}")
    check("角色已安装", (d1 / "agents" / "first-reviewer-a" / "agent.md").is_file()
          and (d1 / "agents" / "first-reviewer-b" / "agent.md").is_file()
          and (d1 / "agents" / "reviewer" / "agent.md").is_file())
    a_text = read(d1 / "agents" / "first-reviewer-a" / "agent.md")
    b_text = read(d1 / "agents" / "first-reviewer-b" / "agent.md")
    r_text = read(d1 / "agents" / "reviewer" / "agent.md")
    check("--model-a 已写入", 'model: "minimax/MiniMax-M4"' in a_text and "<model-a>" not in a_text)
    check("--model-b 已写入", 'model: "opencode-go/deepseek-v4.1-flash"' in b_text)
    check("--model-final 已写入", 'model: "zhipu-ai-coding-plan/glm-5.4"' in r_text)
    check("skill 已安装", (d1 / "skills" / "staged-review" / "SKILL.md").is_file()
          and (d1 / "skills" / "staged-review" / "references" / "task-templates.md").is_file())
    ag = read(d1 / "AGENTS.md")
    check("AGENTS.md 含起止标记块", ag.startswith(INSTALL.BEGIN) and ag.rstrip().endswith(INSTALL.END))
    check("AGENTS.md 含全局调度标题", "# MCode 三阶段审查 · 全局调度约定" in ag)
    check("首次安装不产生备份", backup_dirs(d1) == [])
    check("已替换模型时不提示占位符", "占位符" not in out)

    print("\n[5] 重复安装幂等")
    snap = {p.relative_to(d1): p.read_bytes() for p in d1.rglob("*") if p.is_file()}
    code, out = run_install(["--data-dir", str(d1)] + MODEL_ARGS)
    snap2 = {p.relative_to(d1): p.read_bytes() for p in d1.rglob("*") if p.is_file()}
    check("二次安装退出码 0", code == 0)
    check("所有文件字节不变", snap == snap2)
    check("输出显示相同与零新建", "相同  AGENTS.md" in out and "新建 0" in out)
    check("二次安装不产生备份", backup_dirs(d1) == [])

    print("\n[6] 未传模型参数：提示占位符且落地文件仍为占位符")
    d_no = TMP / "noplace"
    code, out = run_install(["--data-dir", str(d_no)])
    check("退出码 0", code == 0)
    check("输出含占位符警告", "占位符" in out and "first-reviewer-a" in out)
    check("落地文件仍带占位符", "<model-a>" in read(d_no / "agents" / "first-reviewer-a" / "agent.md"))

    print("\n[7] 非法模型参数被拒绝且不写文件")
    d_bad = TMP / "badmodel"
    code1, out1 = run_install(["--data-dir", str(d_bad), "--model-a", "bad model"])
    code2, out2 = run_install(["--data-dir", str(d_bad), "--model-b", "no-slash"])
    d_bad_nl = TMP / "badmodel_nl"
    code3, out3 = run_install(["--data-dir", str(d_bad_nl), "--model-a", "minimax/M4\n"])
    check("含空格被拒绝", code1 != 0)
    check("缺 provider 前缀被拒绝", code2 != 0)
    check("尾随换行被拒绝", code3 != 0)
    check("拒绝后未写任何文件", not d_bad.exists() and not d_bad_nl.exists())

    print("\n[8] 已有 AGENTS.md：追加并保留原文")
    d2 = TMP / "merge"
    d2.mkdir(parents=True)
    (d2 / "AGENTS.md").write_text("# 我的规则\n- 保留这一段\n", encoding="utf-8")
    code, out = run_install(["--data-dir", str(d2)] + MODEL_ARGS)
    merged = read(d2 / "AGENTS.md")
    check("退出码 0", code == 0)
    check("原文保留在前", merged.startswith("# 我的规则\n- 保留这一段\n"))
    check("追加了标记块", merged.count(INSTALL.BEGIN) == 1 and merged.count(INSTALL.END) == 1)
    check("追加前备份了原 AGENTS.md", len(backup_dirs(d2)) == 1
          and "保留这一段" in read(backup_dirs(d2)[0] / "AGENTS.md"))
    out2 = run_install(["--data-dir", str(d2)] + MODEL_ARGS)[1]
    check("再次安装不改变 AGENTS.md", "相同  AGENTS.md" in out2 and read(d2 / "AGENTS.md") == merged)
    check("再次安装不新增备份", len(backup_dirs(d2)) == 1)

    print("\n[9] 已有旧标记块：原位替换、块外内容不动")
    d3 = TMP / "block"
    d3.mkdir(parents=True)
    (d3 / "AGENTS.md").write_text(
        "前文\n" + INSTALL.BEGIN + "\nOLD\n" + INSTALL.END + "\n后文\n", encoding="utf-8")
    code, out = run_install(["--data-dir", str(d3)] + MODEL_ARGS)
    updated = read(d3 / "AGENTS.md")
    check("退出码 0", code == 0)
    check("旧块内容被替换", "OLD" not in updated and "# MCode 三阶段审查 · 全局调度约定" in updated)
    check("块外前后文保留", updated.startswith("前文\n") and updated.endswith("后文\n"))
    check("仍只有一个标记块", updated.count(INSTALL.BEGIN) == 1 and updated.count(INSTALL.END) == 1)
    check("更新前备份了旧版 AGENTS.md", len(backup_dirs(d3)) == 1
          and "OLD" in read(backup_dirs(d3)[0] / "AGENTS.md"))

    print("\n[10] 内容冲突：默认跳过，--force 先备份再覆盖")
    p_a = d1 / "agents" / "first-reviewer-a" / "agent.md"
    p_a.write_text(read(p_a) + "\nUSER-EDIT\n", encoding="utf-8")
    code, out = run_install(["--data-dir", str(d1)] + MODEL_ARGS)
    check("无 --force 退出码 0", code == 0)
    check("跳过并提示 --force", "跳过  agents/first-reviewer-a/agent.md" in out and "--force" in out)
    check("用户改动未被覆盖", "USER-EDIT" in read(p_a))
    check("角色冲突不产生备份", backup_dirs(d1) == [])
    code, out = run_install(["--data-dir", str(d1), "--force"] + MODEL_ARGS)
    check("--force 退出码 0", code == 0)
    check("--force 后恢复模板内容", "USER-EDIT" not in read(p_a) and 'model: "minimax/MiniMax-M4"' in read(p_a))
    backups = backup_dirs(d1)
    check("生成了备份目录", len(backups) == 1)
    bak_file = backups[0] / "agents" / "first-reviewer-a" / "agent.md" if backups else None
    check("备份含用户改动前的文件", bool(bak_file and bak_file.is_file() and "USER-EDIT" in read(bak_file)))
    check("输出打印备份目录", "_backup" in out)

    print("\n[11] AGENTS.md 块内容被改动：自动还原标记块并备份旧版")
    d4 = TMP / "conflict_agents"
    run_install(["--data-dir", str(d4)] + MODEL_ARGS)
    ag_path = d4 / "AGENTS.md"
    tampered = read(ag_path).replace("# MCode 三阶段审查 · 全局调度约定", "# TAMPERED", 1)
    ag_path.write_text(tampered, encoding="utf-8")
    code, out = run_install(["--data-dir", str(d4)] + MODEL_ARGS)
    check("自动更新标记块", code == 0 and "TAMPERED" not in read(ag_path))
    check("仅标记块被改回、其余未动", read(ag_path).count(INSTALL.BEGIN) == 1)
    check("旧版 AGENTS.md 已备份", len(backup_dirs(d4)) == 1
          and "TAMPERED" in read(backup_dirs(d4)[0] / "AGENTS.md"))

    print("\n[12] 合并后超过 32KB：默认中止且不写文件，--allow-oversize 才继续")
    d5 = TMP / "big"
    d5.mkdir(parents=True)
    big_original = "# big\n" + ("x" * 33000) + "\n"
    (d5 / "AGENTS.md").write_text(big_original, encoding="utf-8")
    code, out = run_install(["--data-dir", str(d5), "--dry-run"] + MODEL_ARGS)
    check("超限默认非零退出", code == 2, f"code={code}")
    check("输出 32KB 警告与 --allow-oversize 指引", "32KB" in out and "--allow-oversize" in out)
    check("dry-run 超限不落任何文件", not (d5 / "agents").exists() and read(d5 / "AGENTS.md") == big_original)
    code, out = run_install(["--data-dir", str(d5), "--dry-run", "--allow-oversize"] + MODEL_ARGS)
    check("--allow-oversize 下 dry-run 退出 0", code == 0)
    check("--allow-oversize 输出继续提示", "allow-oversize：继续写入" in out)
    code, out = run_install(["--data-dir", str(d5)] + MODEL_ARGS)
    check("正式安装超限中止且无文件落地", code == 2 and not (d5 / "agents").exists() and read(d5 / "AGENTS.md") == big_original)

    print("\n[13] 标记块异常 / 非 UTF-8：报错且不改文件")
    for tag, txt in [
        ("残缺", "前文\n" + INSTALL.BEGIN + "\n没有结束标记\n"),
        ("顺序颠倒", "前文\n" + INSTALL.END + "\n中间\n" + INSTALL.BEGIN + "\n"),
        ("重复", INSTALL.BEGIN + "\nA\n" + INSTALL.END + "\n" + INSTALL.BEGIN + "\nB\n" + INSTALL.END + "\n"),
    ]:
        dd = TMP / ("broken_" + tag)
        dd.mkdir(parents=True)
        (dd / "AGENTS.md").write_text(txt, encoding="utf-8")
        before = read(dd / "AGENTS.md")
        code, out = run_install(["--data-dir", str(dd)] + MODEL_ARGS)
        check(f"标记块{tag}：非零退出", code != 0, f"code={code}")
        check(f"标记块{tag}：文件保持原样", read(dd / "AGENTS.md") == before)
        check(f"标记块{tag}：没有文件落地", not (dd / "agents").exists())
    d6b = TMP / "nonutf8"
    d6b.mkdir(parents=True)
    bad_bytes = b"# mine\n\xff\xfe bad\n"
    (d6b / "AGENTS.md").write_bytes(bad_bytes)
    code, out = run_install(["--data-dir", str(d6b)] + MODEL_ARGS)
    check("非 UTF-8：非零退出并提示", code != 0 and "UTF-8" in out)
    check("非 UTF-8：原文件字节不变", (d6b / "AGENTS.md").read_bytes() == bad_bytes)
    check("非 UTF-8：没有文件落地", not (d6b / "agents").exists())

    print("\n[14] 冲突跳过 × 占位符：带模型参数重装仍提示，加 --force 才修复")
    d8 = TMP / "placeholder_conflict"
    code, out = run_install(["--data-dir", str(d8)])
    check("首次无模型安装退出 0 且告警", code == 0 and "占位符" in out)
    code, out = run_install(["--data-dir", str(d8)] + MODEL_ARGS)
    check("带模型参数重装退出 0", code == 0)
    check("重装后仍提示占位符并说明 --force", "占位符" in out and "--force" in out)
    check("重装后落地文件仍为占位符", "<model-a>" in read(d8 / "agents" / "first-reviewer-a" / "agent.md"))
    check("占位符未清时不给成功提示", "先处理上面的模型问题" in out and "重开一个 MCode 会话后生效；" not in out)
    code, out = run_install(["--data-dir", str(d8), "--force"] + MODEL_ARGS)
    check("--force 重装后占位符消失", code == 0 and "占位符" not in out)
    check("--force 重装后模型写入", 'model: "minimax/MiniMax-M4"' in read(d8 / "agents" / "first-reviewer-a" / "agent.md"))
    check("--force 重装备份了含占位符的旧文件",
          len(backup_dirs(d8)) == 1 and "<model-a>" in read(backup_dirs(d8)[0] / "agents" / "first-reviewer-a" / "agent.md"))

    print("\n[15] 无关文件不被改动")
    d9 = TMP / "unrelated"
    (d9 / "agents" / "worker").mkdir(parents=True)
    (d9 / "skills" / "other").mkdir(parents=True)
    (d9 / "agents" / "worker" / "agent.md").write_bytes(b"WORKER\n")
    (d9 / "skills" / "other" / "SKILL.md").write_bytes(b"OTHER\n")
    (d9 / "config.yaml").write_bytes(b"defaultModel: x\n")
    (d9 / "AGENTS.md").write_bytes(b"# mine\n")
    code, out = run_install(["--data-dir", str(d9)] + MODEL_ARGS)
    check("安装退出 0", code == 0)
    check("预置无关文件字节不变",
          (d9 / "agents" / "worker" / "agent.md").read_bytes() == b"WORKER\n"
          and (d9 / "skills" / "other" / "SKILL.md").read_bytes() == b"OTHER\n"
          and (d9 / "config.yaml").read_bytes() == b"defaultModel: x\n")
    check("原 AGENTS.md 开头保留", (d9 / "AGENTS.md").read_bytes().startswith(b"# mine\n"))

    print("\n[16] skill 目录含垃圾文件时不安装 .DS_Store / __pycache__")
    copy_root = TMP / "junkrepo"
    shutil.copytree(ROOT, copy_root, ignore=shutil.ignore_patterns(".git", "__pycache__", ".DS_Store"))
    (copy_root / "skills" / "staged-review" / ".DS_Store").write_bytes(b"junk")
    pc = copy_root / "skills" / "staged-review" / "references" / "__pycache__"
    pc.mkdir(parents=True, exist_ok=True)
    (pc / "x.pyc").write_bytes(b"pyc")
    (copy_root / "skills" / "staged-review" / "references" / ".hidden.md").write_text("h", encoding="utf-8")
    d10 = TMP / "junkdata"
    old_root = INSTALL.ROOT
    try:
        INSTALL.ROOT = copy_root
        code, out = run_install(["--data-dir", str(d10)] + MODEL_ARGS)
    finally:
        INSTALL.ROOT = old_root
    inst = d10 / "skills" / "staged-review"
    check("含垃圾目录时安装仍成功", code == 0, f"code={code}")
    check("隐藏文件未安装", not (inst / ".DS_Store").exists() and not (inst / "references" / ".hidden.md").exists())
    check("__pycache__ / .pyc 未安装", not (inst / "references" / "__pycache__").exists() and not list(inst.rglob("*.pyc")))
    check("正常 skill 文件仍安装", (inst / "SKILL.md").is_file() and (inst / "references" / "task-templates.md").is_file())
    check("输出列出被跳过的隐藏/缓存文件",
          "跳过 skill 目录中的隐藏/缓存文件" in out and ".DS_Store" in out and "__pycache__" in out)

    print("\n[17] 写入中途失败：清晰报错并列出已落文件")
    d11 = TMP / "partial"
    (d11 / "agents" / "reviewer" / "agent.md").mkdir(parents=True)
    code, out = run_install(["--data-dir", str(d11)] + MODEL_ARGS)
    check("遇阻退出非零且不抛 traceback", code == 1, f"code={code}")
    check("输出说明失败路径与已落文件",
          "处理 agents/reviewer/agent.md 失败" in out and "本次已写入/修改" in out
          and "agents/first-reviewer-a/agent.md" in out)
    check("前序文件确已落地（部分状态如实报告）", (d11 / "agents" / "first-reviewer-a" / "agent.md").is_file())

    print("\n[18] 占位符判定边界：合法 your-provider key 不误报；非 UTF-8 落地文件给出告警")
    d12 = TMP / "legit_your_provider"
    legit_args = [
        "--model-a", "mycorp/your-provider-x",
        "--model-b", "custom_provider:opencode-go/deepseek-v4.1-flash",
        "--model-final", "custom_provider:zhipu-ai-coding-plan/glm-5.4",
    ]
    code, out = run_install(["--data-dir", str(d12)] + legit_args)
    check("合法 your-provider key 不误报", code == 0 and "占位符" not in out and "无法确认模型状态" not in out)
    check("合法 your-provider key 已写入",
          'model: "mycorp/your-provider-x"' in read(d12 / "agents" / "first-reviewer-a" / "agent.md"))
    d13 = TMP / "nonutf8_agent"
    pa = d13 / "agents" / "first-reviewer-a" / "agent.md"
    pa.parent.mkdir(parents=True)
    pa.write_bytes(b"\xff\xfe not utf8 placeholder <model-a>")
    code, out = run_install(["--data-dir", str(d13)] + MODEL_ARGS)
    check("非 UTF-8 落地文件给出告警而非静默跳过",
          code == 0 and "不是有效 UTF-8" in out and "无法确认模型状态" in out)
    check("非 UTF-8 落地文件告警时不给成功提示",
          "先处理上面的模型问题" in out and "重开一个 MCode 会话后生效；" not in out)

    print(f"\n通过 {len(PASS)}，失败 {len(FAIL)}")
    if FAIL:
        print("失败项：")
        for item in FAIL:
            print(f"  - {item}")
        return 1
    return 0


if __name__ == "__main__":
    try:
        code = main()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    sys.exit(code)
