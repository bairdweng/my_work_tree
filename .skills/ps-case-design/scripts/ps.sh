#!/bin/bash
# Photoshop MCP 调用封装
# 用法: ./ps.sh <toolName> '<jsonArgs>'
#   例: ./ps.sh photoshop_get_state '{}'
#       ./ps.sh photoshop_export_as '{"path":"/tmp/a.png","format":"png","document_id":84}'
# 必须覆盖 HOME，否则 Photoshop 的 MCP 服务会去写 ~/.photoshop-mcp 而被沙箱拒绝（EACCES）。
set -euo pipefail

PS_MCP_DIR="${PS_MCP_DIR:-/Users/baird/Library/Application Support/Doubao/Default/.doubao/agent_mode/workspace/ps-mcp}"

cd "$PS_MCP_DIR"
export HOME="$PS_MCP_DIR/ps-home"
mkdir -p "$PS_MCP_DIR/ps-home/peek"

ARGS="${2:-{\}}"
exec node psc.mjs "$1" "$ARGS"
