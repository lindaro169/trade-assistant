#!/usr/bin/env bash
# 安装外贸助手（Mac / Linux）：调用跨平台 install.py，把总入口和 13 个子技能并排复制到 AI 工具技能目录。
# 用法：./install.sh            装到 Claude Code（~/.claude/skills/）
#       ./install.sh --codex    装到 Codex（~/.agents/skills/）
#       ./install.sh --cursor   装到 Cursor（~/.cursor/skills/）
#       ./install.sh --both     同时装到 Claude Code 和 Codex
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
if [ $# -eq 0 ]; then
  exec python3 "$SRC/install.py" --claude
else
  exec python3 "$SRC/install.py" "$@"
fi
