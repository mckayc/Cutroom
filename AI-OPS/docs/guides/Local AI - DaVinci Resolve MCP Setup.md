# Local AI: DaVinci Resolve MCP setup

Installed Dec 14, 2026 by Claude. Open-source server: samuelgursky/davinci-resolve-mcp (MIT), compound mode (37 tools).

## Where it is
- Server: `C:\local-ai\davinci-resolve-mcp\`
- Python environment: `C:\local-ai\davinci-resolve-mcp\venv\` (Python 3.12, `mcp` 1.30)
- Launcher: `C:\local-ai\davinci-resolve-mcp\start-resolve-mcp.bat`. It sets the Resolve scripting paths and starts the server.
- I did **not** run the repo's `install.py`, because it can rewrite the settings of other AI apps (Claude Desktop, Cursor and so on). Nothing else on your PC was changed.

Tested: it started, listed its 37 tools, and read your open project ("Air Fryers - What to Know") through Resolve.

## Add it to Unsloth
1. Open Resolve first. External scripting is already set to Local.
2. In the Unsloth chat, open the **MCP** menu and add a **custom / local (stdio) server**:
   - Name: `davinci-resolve`
   - Command: `C:\local-ai\davinci-resolve-mcp\start-resolve-mcp.bat`
   - Arguments: none (add `--full` for the 390-tool version; not recommended for a local model)
3. If it asks for JSON instead, paste:
```json
{
  "mcpServers": {
    "davinci-resolve": {
      "command": "C:\\local-ai\\davinci-resolve-mcp\\start-resolve-mcp.bat",
      "args": []
    }
  }
}
```
4. Tick the permission box, click **Test connection**, then **Enable**.
5. Load Qwen4-35B-A3B with **thinking on** and tool calling enabled.

## First things to try (in order)
1. "What project and timeline are open in Resolve?"
2. "List the clips on video track 2 of the current timeline."
3. "Add a blue marker at 00:01:20:00 named Test."
4. "Render the current timeline with the MP4 - Quality preset to D:\...\Renders."

Save your project before trying anything that changes it, and test on a copy of a project first.

## Notes
- It talks to whichever project is open in Resolve, the same as I do. Don't run it and me on Resolve at the same time.
- Close OBS (and Amuse) when running the model alongside Resolve, so they aren't fighting over the RTX 3060's 12 GB.
- Tool reference: `C:\local-ai\davinci-resolve-mcp\docs\`. The `knowledge` tool also answers API questions.
- To update later: download the new version over the folder, then run `venv\Scripts\pip install -r requirements.txt`.
