#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""short-drama-factory Skill 一键安装器

把本仓库（根目录即 Skill 本体，SKILL.md 在根）安装到 Claude Code / Agent 的
skills 目录，使其可被自动发现并按 SKILL.md 的触发词调用。

用法:
    # 安装到用户级（默认，~/.claude/skills/short-drama-factory）
    python3 scripts/install_skill.py

    # 安装到当前项目级（./.claude/skills/short-drama-factory，适合在本仓库内直接使用）
    python3 scripts/install_skill.py --project

    # 指定目标目录
    python3 scripts/install_skill.py --target ~/.claude/skills/short-drama-factory

    # 安装后自动跑一遍 6 引擎自检（默认开启）
    python3 scripts/install_skill.py --project --verify

    # 仅校验，不安装
    python3 scripts/install_skill.py --check-only

说明:
    - 复制范围: SKILL.md / references/ / scripts/ / templates/ / assets/ / e2e/
      以及 README.md / CHANGELOG.md / LICENSE / .sosoclaw-market.json
    - 排除: .git / .claude（防止项目级安装时递归复制自身）/ __pycache__ / *.pyc
    - 已存在目标目录时默认覆盖重装（先删后拷），保证与仓库根保持一致。
"""
import argparse
import filecmp
import os
import re
import shutil
import subprocess
import sys

SKILL_NAME = "short-drama-factory"
COPY_ITEMS = [
    "SKILL.md",
    "references",
    "scripts",
    "templates",
    "assets",
    "e2e",
    "README.md",
    "CHANGELOG.md",
    "LICENSE",
    ".sosoclaw-market.json",
]
EXCLUDE_DIRS = {".git", ".claude", "__pycache__", ".pytest_cache"}
EXCLUDE_SUFFIXES = (".pyc", ".pyo")


def repo_root():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def validate_skill(skill_dir):
    """校验 SKILL.md frontmatter: name 必须与目录名一致、description 非空。"""
    skill_md = os.path.join(skill_dir, "SKILL.md")
    errors = []
    if not os.path.isfile(skill_md):
        return [f"缺少 SKILL.md: {skill_md}"]
    with open(skill_md, encoding="utf-8") as f:
        head = f.read(4096)
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", head, re.S)
    if not m:
        return ["SKILL.md 缺少 YAML frontmatter（--- 包裹）"]
    fm = m.group(1)
    name_m = re.search(r"^name:\s*(.+)$", fm, re.M)
    desc_m = re.search(r"^description:\s*(.+)$", fm, re.M)
    if not name_m:
        errors.append("frontmatter 缺少 name")
    elif name_m.group(1).strip() != os.path.basename(os.path.abspath(skill_dir)):
        errors.append(
            f"name={name_m.group(1).strip()!r} 与目录名 "
            f"{os.path.basename(os.path.abspath(skill_dir))!r} 不一致"
        )
    if not desc_m or len(desc_m.group(1).strip()) < 20:
        errors.append("frontmatter description 缺失或过短（需说明触发场景）")
    # SKILL.md 引用的关键文件必须存在
    for rel in ["references/genre-map.md", "scripts/validate_episode.py",
                "scripts/run_all_checks.py", "templates/episode-format.md"]:
        if not os.path.exists(os.path.join(skill_dir, rel)):
            errors.append(f"SKILL.md 引用文件缺失: {rel}")
    return errors


def copy_skill(src, dst):
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    os.makedirs(dst, exist_ok=True)
    copied = []
    for item in COPY_ITEMS:
        s = os.path.join(src, item)
        d = os.path.join(dst, item)
        if not os.path.exists(s):
            print(f"  [skip] 源不存在: {item}")
            continue
        if os.path.isdir(item and s):
            def _ignore(dirpath, names):
                return [n for n in names
                        if n in EXCLUDE_DIRS or n.endswith(EXCLUDE_SUFFIXES)]
            shutil.copytree(s, d, ignore=_ignore)
        else:
            shutil.copy2(s, d)
        copied.append(item)
    return copied


def verify_install(dst):
    print("  -> 校验已安装 Skill ...")
    errs = validate_skill(dst)
    if errs:
        for e in errs:
            print(f"  [FAIL] {e}")
        return False
    print("  [OK] SKILL.md frontmatter 与引用文件校验通过")
    checker = os.path.join(dst, "scripts", "run_all_checks.py")
    if os.path.isfile(checker):
        print("  -> 运行 6 引擎自检 ...")
        res = subprocess.run([sys.executable, checker],
                             capture_output=True, text=True)
        sys.stdout.write(res.stdout)
        if res.stderr:
            sys.stderr.write(res.stderr)
        if res.returncode != 0:
            print("  [FAIL] 引擎自检未通过")
            return False
        print("  [OK] 6 引擎自检全部 PASSED")
    return True


def main():
    ap = argparse.ArgumentParser(description="安装 short-drama-factory skill")
    ap.add_argument("--target", default=None, help="目标目录（默认用户级）")
    ap.add_argument("--project", action="store_true",
                    help="安装到当前项目 .claude/skills/ 下")
    ap.add_argument("--verify", action="store_true", default=True,
                    help="安装后运行自检（默认开启）")
    ap.add_argument("--no-verify", dest="verify", action="store_false")
    ap.add_argument("--check-only", action="store_true", help="仅校验仓库本体，不安装")
    args = ap.parse_args()

    src = repo_root()
    print(f"Skill 源: {src}")

    if args.check_only:
        errs = validate_skill(src)
        if errs:
            for e in errs:
                print(f"[FAIL] {e}")
            return 1
        print("[OK] 仓库本体校验通过（SKILL.md frontmatter + 引用文件齐全）")
        return 0

    if args.target:
        dst = os.path.expanduser(args.target)
    elif args.project:
        dst = os.path.join(src, ".claude", "skills", SKILL_NAME)
    else:
        dst = os.path.expanduser(os.path.join("~", ".claude", "skills", SKILL_NAME))

    # 防止把自己拷进自己（目标在源内部且未排除时）
    if os.path.commonpath([os.path.abspath(src), os.path.abspath(dst)]) == os.path.abspath(src) \
            and ".claude" not in os.path.abspath(dst):
        print("[FAIL] 目标目录位于源内部且不在 .claude 下，拒绝安装以防递归复制")
        return 1

    print(f"安装目标: {dst}")
    copied = copy_skill(src, dst)
    print(f"  已复制: {', '.join(copied)}")

    ok = True
    if args.verify:
        ok = verify_install(dst)

    print("")
    print("安装完成 ✅ 触发方式（任选其一）:")
    print("  /立项大纲  /全剧大纲  /分集规划  /写剧本 第N集  /剧本医生")
    print("  /极速短剧  /合规审核  /连写 N-M  /终检  /剧本优化")
    print(f"  Skill 目录: {dst}")
    print("  更新方法: 改完仓库根文件后重跑本脚本即可同步到安装目录。")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
