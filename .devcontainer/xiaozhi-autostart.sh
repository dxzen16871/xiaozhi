#!/usr/bin/env bash
# Xiaozhi MCP bridge finite autostart (Hermes pattern).
# Called from postCreateCommand and postStartCommand. Logs to a persistent
# file under /workspaces (not /tmp, which is wiped on stop/start).
# Finite: starts the bridge detached, waits 60s, checks, retries once,
# then EXITS. No infinite heartbeat loop.
LOG="/workspaces/.xiaozhi-autostart.log"
log() { echo "[$(date -u '+%Y-%m-%dT%H:%M:%SZ')] $*" >> "$LOG"; }
is_running() { pgrep -f "[m]cp_pipe.py" >/dev/null 2>&1; }
log "xiaozhi-autostart: start"
if [ -z "${MCP_ENDPOINT:-}" ]; then log "ERROR: MCP_ENDPOINT is missing, aborting"; exit 1; fi
if [ ! -f "$HOME/mcp_pipe.py" ]; then log "mcp_pipe.py missing, downloading it"; if ! curl -fsSL -o "$HOME/mcp_pipe.py" https://raw.githubusercontent.com/78/mcp-calculator/main/mcp_pipe.py; then log "ERROR: download of mcp_pipe.py failed"; exit 1; fi; log "downloaded mcp_pipe.py"; fi
cd "$(dirname "$0")/.." || { log "ERROR: cannot cd to repo root"; exit 1; }
if is_running; then log "skip: bridge already running"; exit 0; fi
log "starting bridge (attempt 1)"
setsid nohup python "$HOME/mcp_pipe.py" mcp/xiaozhi_tools.py > /tmp/mcp.log 2>&1 </dev/null &
log "starting: launched, waiting 60 seconds"
sleep 60
if is_running; then log "success: bridge running after attempt 1"; exit 0; fi
log "retry: bridge not running after 60 seconds, starting again (attempt 2, appending to /tmp/mcp.log)"
setsid nohup python "$HOME/mcp_pipe.py" mcp/xiaozhi_tools.py >> /tmp/mcp.log 2>&1 </dev/null &
log "retry: launched, waiting 60 seconds"
sleep 60
if is_running; then log "success: bridge running after attempt 2"; exit 0; fi
log "ERROR: bridge still not running after retry"
exit 1
