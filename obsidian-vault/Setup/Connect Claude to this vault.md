---
title: "Connect Claude to this vault"
tags:
  - trading
  - setup
---
# Connect Claude to this vault

> [!warning] What this connects
> The Claude Code MCP plugin runs a server inside Obsidian on **your computer**. It lets Claude Code and Claude
> Desktop **running on that computer** read and write this vault. It does not connect a cloud Claude Code session.
> To work on the vault from a cloud session, pull the repo branch and run `tools/build_obsidian_vault.py`.

## 1. Plugin (github.com/iansinnott/obsidian-claude-code-mcp, id `claude-code-mcp`, desktop only)
Its README does not document a community-store install. Install it from the repo's GitHub releases or build it:
copy `main.js`, `manifest.json` and `styles.css` into `<this vault>/.obsidian/plugins/claude-code-mcp/`, then in
Obsidian: Settings -> Community plugins -> turn off Restricted mode -> enable "Claude Code MCP".
Review the code first: it is third-party and gets read/write access to the vault.

## 2. Claude Code (terminal)
Run `claude`, type `/ide`, choose **Obsidian**. It connects over WebSocket automatically.

## 3. Claude Desktop
Needs Node.js. In `claude_desktop_config.json` (macOS `~/Library/Application Support/Claude/`, Windows `%APPDATA%\Claude\`):
```json
{ "mcpServers": { "obsidian": { "command": "npx", "args": ["mcp-remote", "http://localhost:22360/sse"], "env": {} } } }
```
Restart Claude Desktop. Default port is 22360 (changeable in the plugin settings).

## 4. Skills that teach Claude Obsidian syntax (github.com/obsidianmd/obsidian-skills)
`claude plugin marketplace add obsidianmd/obsidian-skills` then `claude plugin install obsidian@obsidian-skills`.
