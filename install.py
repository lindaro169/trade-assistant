#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""外贸助手（trade-assistant）跨平台一键安装脚本（支持 Mac / Windows / Linux）。只用 Python 3.8+ 标准库。

用法：
  python3 install.py                        交互式选择（或默认装到 Claude Code）
  python3 install.py --claude               装到 Claude Code (~/.claude/skills)
  python3 install.py --codex                装到 Codex (~/.agents/skills)
  python3 install.py --cursor               装到 Cursor (~/.cursor/skills)
  python3 install.py --both                 同时装到 Claude Code 和 Codex
  python3 install.py --target <目录>         装到自定义技能目录
  python3 install.py --data-dir <目录>       顺手把客户数据目录写入 ~/.trade-assistant.json（免配环境变量）
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

MIN_PY = (3, 8)


def check_python():
    if sys.version_info < MIN_PY:
        print(f"[错误] 需要 Python {MIN_PY[0]}.{MIN_PY[1]} 及以上，当前版本：{sys.version.split()[0]}")
        print("请到 https://www.python.org/downloads/ 下载安装后重试（Windows 安装时请勾选 Add Python to PATH）。")
        sys.exit(1)


def copy_clean(src: Path, dst: Path):
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(
        src,
        dst,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store", ".git", ".env", "trade-data"),
    )


def install_to(src_root: Path, target_dir: Path):
    target_dir = target_dir.expanduser().resolve()
    target_dir.mkdir(parents=True, exist_ok=True)

    # 1. 安装总入口 trade-assistant
    main_dst = target_dir / "trade-assistant"
    if main_dst.exists():
        shutil.rmtree(main_dst)
    main_dst.mkdir(parents=True, exist_ok=True)
    for item in ("SKILL.md", "scripts", "references", "templates"):
        s = src_root / item
        if not s.exists():
            continue
        if s.is_dir():
            copy_clean(s, main_dst / item)
        else:
            shutil.copy2(s, main_dst / item)
    print(f"  [OK] trade-assistant -> {main_dst}")

    # 2. 并排安装 skills/ 里的 13 个子技能
    skills_src = src_root / "skills"
    count = 1
    if skills_src.is_dir():
        for d in sorted(skills_src.iterdir()):
            if d.is_dir() and (d / "SKILL.md").exists():
                copy_clean(d, target_dir / d.name)
                print(f"  [OK] {d.name} -> {target_dir / d.name}")
                count += 1
    print(f"共安装 {count} 个技能到：{target_dir}\n")
    return main_dst / "scripts" / "db.py"


def main():
    check_python()
    ap = argparse.ArgumentParser(description="外贸助手（trade-assistant）跨平台安装脚本")
    ap.add_argument("--claude", action="store_true", help="安装到 Claude Code (~/.claude/skills)")
    ap.add_argument("--codex", action="store_true", help="安装到 Codex (~/.agents/skills)")
    ap.add_argument("--cursor", action="store_true", help="安装到 Cursor (~/.cursor/skills)")
    ap.add_argument("--both", action="store_true", help="同时安装到 Claude Code 和 Codex")
    ap.add_argument("--target", action="append", help="自定义安装目标目录（可多次指定）")
    ap.add_argument("--data-dir", help="可选：设置客户数据目录并写入 ~/.trade-assistant.json（免配环境变量）")
    a = ap.parse_args()

    src_root = Path(__file__).resolve().parent
    targets = []
    if a.claude or a.both:
        targets.append(Path.home() / ".claude" / "skills")
    if a.codex or a.both:
        targets.append(Path.home() / ".agents" / "skills")
    if a.cursor:
        targets.append(Path.home() / ".cursor" / "skills")
    if a.target:
        targets.extend(Path(t) for t in a.target)

    if not targets:
        if sys.stdin.isatty():
            print("请选择要安装到哪个 AI 工具（直接回车默认选 1）：")
            print("  1. Claude Code（~/.claude/skills）")
            print("  2. Codex（~/.agents/skills）")
            print("  3. Claude Code + Codex 都装")
            print("  4. Cursor（~/.cursor/skills）")
            choice = input("请输入数字 [1-4]：").strip() or "1"
            mapping = {
                "1": [Path.home() / ".claude" / "skills"],
                "2": [Path.home() / ".agents" / "skills"],
                "3": [Path.home() / ".claude" / "skills", Path.home() / ".agents" / "skills"],
                "4": [Path.home() / ".cursor" / "skills"],
            }
            targets = mapping.get(choice, [Path.home() / ".claude" / "skills"])
        else:
            targets = [Path.home() / ".claude" / "skills"]

    print("\n开始安装外贸助手（trade-assistant）...")
    db_script = None
    for t in targets:
        db_script = install_to(src_root, t)

    if a.data_dir and db_script:
        subprocess.run([sys.executable, str(db_script), "config", "--data-dir", a.data_dir], check=True)

    # 初始化客户库并打印生效路径
    if db_script and db_script.exists():
        res = subprocess.run([sys.executable, str(db_script), "paths"], capture_output=True, text=True, check=True)
        info = json.loads(res.stdout)
        print("========================================")
        print("安装完成！客户库已自动初始化：")
        print(f"  数据目录：{info['data_dir']}（来源：{info.get('config_source', 'default')}）")
        print(f"  数据库：  {info['db']}")
        print("  说明：你的客户数据与技能程序分开存放，以后升级技能包不会覆盖你的客户库。")
        print("\n下一步：打开你的 AI 工具，直接输入：")
        print("  外贸助手，开始")
        print("========================================")


if __name__ == "__main__":
    main()
