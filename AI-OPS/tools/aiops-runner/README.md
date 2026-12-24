# AI-OPS runner (MCP server)

Lets any AI that speaks MCP run McKay's AI-OPS pipeline and Cutroom on this PC, without DaVinci Resolve.
It is not a shell: only the tools below, and only on project folders under the projects root.
Standard library Python only, nothing to install. Log: `AI-OPS\logs\aiops-runner.log`.

Tools: status, list_projects, project_status, run_step, run_steps, stop, step_log, restart_cutroom, llm (start/stop/status Qwen),
post_message / read_messages (shared inbox at `AI-OPS\inbox\messages.jsonl`, so different AIs can leave each other notes).

## Add it to an AI (same command everywhere)
Command `C:\Python314\python.exe`, argument `D:\AI\AI-OPS\tools\aiops-runner\server.py`.

**Claude desktop app** (also gives the cloud Claude access): open `%APPDATA%\Claude\claude_desktop_config.json`
(Settings > Developer > Edit Config) and add inside `"mcpServers"` (keep the DaVinci Resolve entry that is already there):
```json
"aiops-runner": {
  "command": "C:\\Python314\\python.exe",
  "args": ["D:\\AI\\AI-OPS\\tools\\aiops-runner\\server.py"]
}
```
Then quit the Claude desktop app fully (tray icon > Quit) and open it again.

**Claude Code:** `claude mcp add aiops-runner -- C:\Python314\python.exe D:\AI\AI-OPS\tools\aiops-runner\server.py`

**Codex** (`%USERPROFILE%\.codex\config.toml`):
```toml
[mcp_servers.aiops-runner]
command = "C:\\Python314\\python.exe"
args = ["D:\\AI\\AI-OPS\\tools\\aiops-runner\\server.py"]
```

**Gemini CLI** (`%USERPROFILE%\.gemini\settings.json`) and **Cursor** (`%USERPROFILE%\.cursor\mcp.json`): add the same
`"aiops-runner": {"command": ..., "args": [...]}` entry under `"mcpServers"`.

## Rules for every AI using it
Read `D:\AI\AI-OPS\AGENTS.md` first. Sign your inbox messages (`sender`: claude-cloud, claude-code, codex, gemini...).
