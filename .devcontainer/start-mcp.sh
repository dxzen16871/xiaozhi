#!/usr/bin/env bash
# Codespaces 启动时自动：装依赖、拉 mcp_pipe.py、连官方 MCP 接入点、后台拉起桥接。
# 配置缺失时明确报错，不静默失败。听完关掉 Codespaces 省额度。
set -e
cd "$(dirname "$0")/.."
if [ -z "$MCP_ENDPOINT" ]; then
  echo "ERROR: 未设置 MCP_ENDPOINT（Codespaces secrets 里放官方控制台复制的 wss://api.xiaozhi.me/mcp/?token=...）" >&2
  exit 1
fi
if [ ! -f "$HOME/mcp_pipe.py" ]; then
  echo "下载 mcp_pipe.py ..."
  curl -fsSL -o "$HOME/mcp_pipe.py" https://raw.githubusercontent.com/78/mcp-calculator/main/mcp_pipe.py || {
    echo "ERROR: 下载 mcp_pipe.py 失败，请检查该仓库路径" >&2; exit 1; }
fi
echo "启动 MCP 桥接（每 60 秒心跳，日志持续显示）..."
nohup python "$HOME/mcp_pipe.py" mcp/xiaozhi_tools.py > /tmp/mcp.log 2>&1 &
echo "MCP 工具进程已启动，日志：/tmp/mcp.log；现在可以唤醒小智问“今天有什么新闻”。"
while true; do sleep 60; echo "[heartbeat] $(date -u +%FT%TZ) MCP 桥接运行中"; done
