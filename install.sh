#!/usr/bin/env bash
# 把 wherewhen skill 安装到 Claude Code、Codex、Antigravity。
# 仅当用户上传实景照片/视频询问拍摄地点、具体拍摄时间或要求生成时空推理视频时自动触发；日常识图与代码截图绝不触发。
# 用法：
#   ./install.sh                       装到本机已安装的所有软件
#   ./install.sh claude codex          只装到指定软件（claude / codex / antigravity）
#   ./install.sh --uninstall           卸载（同样可以指定软件）
#   ./install.sh --version             显示版本号
# 已存在的旧版本会移到 ~/.wherewhen-backups/ 下，不会直接删除。

set -euo pipefail

SKILL_NAME="wherewhen"
REPO_DIR="$(cd "$(dirname "$0")" && pwd)"
SRC_DIR="$REPO_DIR/skill/$SKILL_NAME"
VERSION="$(tr -d '[:space:]' < "$REPO_DIR/VERSION" 2>/dev/null || echo unknown)"
BACKUP_ROOT="$HOME/.wherewhen-backups"
STAMP="$(date +%Y%m%d-%H%M%S)"

skills_dir() {
  case "$1" in
    claude)      echo "$HOME/.claude/skills" ;;
    codex)       echo "${CODEX_HOME:-$HOME/.codex}/skills" ;;
    antigravity) echo "$HOME/.gemini/config/skills" ;;
  esac
}

app_present() {
  case "$1" in
    claude)      [ -d "$HOME/.claude" ] ;;
    codex)       [ -d "${CODEX_HOME:-$HOME/.codex}" ] ;;
    antigravity) [ -d "$HOME/.gemini/antigravity" ] || [ -d "$HOME/.gemini/config" ] ;;
  esac
}

backup_existing() {
  local app="$1" target="$2"
  if [ -e "$target" ] || [ -L "$target" ]; then
    mkdir -p "$BACKUP_ROOT"
    mv "$target" "$BACKUP_ROOT/$app-$STAMP"
    echo "  旧版本已移到 $BACKUP_ROOT/$app-$STAMP"
  fi
}

install_one() {
  local app="$1"
  local dir target
  dir="$(skills_dir "$app")"
  target="$dir/$SKILL_NAME"
  echo "[$app] 安装到 $target"
  mkdir -p "$dir"
  backup_existing "$app" "$target"
  cp -R "$SRC_DIR" "$target"
  chmod +x "$target/scripts/synth_expressive_tts.py" 2>/dev/null || true

  case "$app" in
    claude|antigravity)
      # agents/openai.yaml 是 Codex 专用配置，在其他工具中移除保持干净
      rm -rf "$target/agents"
      ;;
    codex)
      ;;
  esac
  echo "  完成"
}

uninstall_one() {
  local app="$1" target
  target="$(skills_dir "$app")/$SKILL_NAME"
  if [ -e "$target" ] || [ -L "$target" ]; then
    echo "[$app] 卸载 $target"
    backup_existing "$app" "$target"
  else
    echo "[$app] 没有安装，跳过"
  fi
}

main() {
  local mode="install" apps=()
  for arg in "$@"; do
    case "$arg" in
      --uninstall) mode="uninstall" ;;
      claude|codex|antigravity) apps+=("$arg") ;;
      -h|--help) sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
      -v|--version) echo "wherewhen v$VERSION"; exit 0 ;;
      *) echo "未知参数：$arg（可用：claude codex antigravity --uninstall --version）" >&2; exit 1 ;;
    esac
  done

  local explicit=1
  if [ ${#apps[@]} -eq 0 ]; then
    apps=(claude codex antigravity)
    explicit=0
  fi

  [ -f "$SRC_DIR/SKILL.md" ] || { echo "找不到 $SRC_DIR/SKILL.md，请在仓库根目录运行" >&2; exit 1; }

  for app in "${apps[@]}"; do
    if [ "$mode" = "uninstall" ]; then
      uninstall_one "$app"
    elif [ $explicit -eq 1 ] || app_present "$app"; then
      install_one "$app"
    else
      echo "[$app] 本机没有检测到，跳过"
    fi
  done

  if [ "$mode" = "install" ]; then
    echo
    echo "已安装 wherewhen v$VERSION"
    echo "自动触发：上传实景照片询问“这是哪里、什么时间拍的”或要求生成推理过程视频时自动调用"
    echo "手动调用：Claude Code 和 Antigravity 输入 /$SKILL_NAME，Codex 输入 \$$SKILL_NAME"
  fi
}

main "$@"
