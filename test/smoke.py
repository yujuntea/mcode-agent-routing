#!/usr/bin/env python3
"""零依赖自测：验证角色模板、skill 文件与安装脚本的行为。

所有写入都发生在系统临时目录，不触碰真实 MCode 数据目录。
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
    check("含空格被拒绝", code1 != 0)
    check("缺 provider 前缀被拒绝", code2 != 0)
    check("拒绝后未写任何文件", not d_bad.exists())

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

    print("\n[13] 标记块残缺：报错且不改文件")
    d6 = TMP / "broken"
    d6.mkdir(parents=True)
    (d6 / "AGENTS.md").write_text("前文\n" + INSTALL.BEGIN + "\n没有结束标记\n", encoding="utf-8")
    before = read(d6 / "AGENTS.md")
    code, out = run_install(["--data-dir", str(d6)] + MODEL_ARGS)
    check("非零退出", code != 0)
    check("文件保持原样", read(d6 / "AGENTS.md") == before)
    check("没有任何文件落地", not (d6 / "agents").exists())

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
