#!/bin/sh
# PreToolUse wrapper around rtk's Claude hook. rtk rewrites `git ...` to
# `rtk git ...`, and Claude Code's worktree isolation refuses any git it
# can't read, so in a worktree session commands mentioning git pass through
# unrewritten. Never blocks: on any doubt, skip the rewrite.
input=$(cat)
cwd=$(printf '%s' "$input" | jq -r '.cwd // ""' 2>/dev/null) || exit 0
cmd=$(printf '%s' "$input" | jq -r '.tool_input.command // ""' 2>/dev/null) || exit 0
case $cwd in
  */.claude/worktrees/*) case $cmd in *git*) exit 0 ;; esac ;;
esac
printf '%s' "$input" | exec "${RTK:-$HOME/.headroom/bin/rtk}" hook claude
