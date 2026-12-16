#!/usr/bin/env python3
"""Build an Obsidian vault from this repo's trading notes.

    python tools/build_obsidian_vault.py [OUT_DIR]      # default: obsidian-vault/

Copies every note (docs/, docs/memory/, research/, backtest/, handoff/, top-level README/MEMORY) into topic
folders, adds YAML frontmatter (tags, source path, date), turns bare references to other notes into [[wikilinks]],
writes an Index note per folder plus a top-level Home note, and a Data note summarising the Databento order-flow
pull if data/ exists. Re-running rebuilds the vault from scratch (OUT_DIR is replaced), so do not hand-edit it:
put your own notes in a separate vault folder and link to these.

Open OUT_DIR in Obsidian via "Open folder as vault". Then install the Claude Code MCP plugin
(github.com/iansinnott/obsidian-claude-code-mcp) from Obsidian's settings on your own computer.
"""
import json, re, shutil, sys, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "obsidian-vault"
SOURCES = [  # (glob under ROOT, vault folder, tag)
    ("docs/memory/*.md", "Memory", "memory"),
    ("docs/*.md", "Docs", "docs"),
    ("research/*.md", "Research", "research"),
    ("backtest/*.md", "Backtest", "backtest"),
    ("handoff/*.txt", "Handoffs", "handoff"),
    ("*.md", "Root", "root"),
]
SKIP = {"MEMORY.md": "Memory index (root)"}


def slug(p):
    return re.sub(r'[\\/:*?"<>|#^\[\]]', "-", p.stem)


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    notes, seen = [], set()
    for pat, folder, tag in SOURCES:
        for src in sorted(ROOT.glob(pat)):
            if src in seen or "obsidian-vault" in src.parts:
                continue
            seen.add(src)
            notes.append((src, folder, tag, slug(src)))
    counts = {}
    for *_, n in notes:
        counts[n.lower()] = counts.get(n.lower(), 0) + 1
    notes = [(s, f, t, ("%s - %s" % (f, n)) if counts[n.lower()] > 1 else n) for s, f, t, n in notes]
    by_path = {s.relative_to(ROOT).as_posix(): n for s, f, t, n in notes}
    names = {n.lower(): n for *_, n in notes}

    def resolve(ref, here):  # a path or bare filename -> note name, if it is one of ours
        p = (here.parent / ref).resolve() if not ref.startswith("/") else Path(ref)
        try:
            n = by_path.get(p.relative_to(ROOT).as_posix())
        except ValueError:
            n = None
        return n or by_path.get(ref) or names.get(slug(Path(ref)).lower())

    def link(text, here):
        def md(m):  # [text](other.md) -> [[Note|text]]
            n = resolve(m.group(2).split("#")[0], here)
            return "[[%s|%s]]" % (n, m.group(1)) if n else m.group(0)
        text = re.sub(r"\[([^\]]+)\]\(([^)\s]+\.(?:md|txt))(?:#[^)]*)?\)", md, text)
        def bare(m):  # `foo.md` mentions -> [[wikilink]]
            n = resolve(m.group(1), here)
            return "[[%s]]" % n if n else m.group(0)
        text = re.sub(r"`([\w./-]+\.(?:md|txt))`", bare, text)
        # inside Markdown tables an alias pipe must be escaped (Obsidian spec)
        return "\n".join(re.sub(r"(\[\[[^\]|]+)\|", r"\1\\|", ln) if ln.lstrip().startswith("|") else ln
                         for ln in text.split("\n"))

    by_folder = {}
    for src, folder, tag, name in notes:
        body = src.read_text(encoding="utf-8", errors="replace")
        if src.suffix == ".txt":
            body = "```text\n%s\n```\n" % body
        fm = "---\ntitle: %s\ntags:\n  - trading\n  - %s\nsource: %s\ndate: %s\n---\n\n" % (
            json.dumps(name), tag, src.relative_to(ROOT).as_posix(), datetime.date.today())
        d = OUT / folder
        d.mkdir(parents=True, exist_ok=True)
        (d / (name + ".md")).write_text(fm + link(body, src), encoding="utf-8")
        by_folder.setdefault(folder, []).append(name)

    extra = data_note()
    if extra:
        (OUT / "Data").mkdir(exist_ok=True)
        (OUT / "Data" / "Databento order-flow pull.md").write_text(extra, encoding="utf-8")
        by_folder["Data"] = ["Databento order-flow pull"]

    (OUT / "Setup").mkdir(exist_ok=True)
    (OUT / "Setup" / "Connect Claude to this vault.md").write_text(SETUP, encoding="utf-8")
    by_folder["Setup"] = ["Connect Claude to this vault"]

    home = ["---\ntags: [trading, index]\n---\n", "# Trading knowledge base\n",
            "Built from the repo by `tools/build_obsidian_vault.py`. Re-run to refresh.\n"]
    for folder, ns in by_folder.items():
        home.append("\n## %s\n" % folder)
        home += ["- [[%s]]" % n for n in ns]
    (OUT / "Home.md").write_text("\n".join(home) + "\n", encoding="utf-8")
    print("wrote %d notes to %s" % (sum(map(len, by_folder.values())) + 1, OUT))


SETUP = """---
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
Needs Node.js. In `claude_desktop_config.json` (macOS `~/Library/Application Support/Claude/`, Windows `%APPDATA%\\Claude\\`):
```json
{ "mcpServers": { "obsidian": { "command": "npx", "args": ["mcp-remote", "http://localhost:22360/sse"], "env": {} } } }
```
Restart Claude Desktop. Default port is 22360 (changeable in the plugin settings).

## 4. Skills that teach Claude Obsidian syntax (github.com/obsidianmd/obsidian-skills)
`claude plugin marketplace add obsidianmd/obsidian-skills` then `claude plugin install obsidian@obsidian-skills`.
"""


def data_note():
    led = ROOT / "data" / "orderflow_nyopen_ledger_NQ.json"
    if not led.exists():
        return None
    l = json.loads(led.read_text())
    days = sorted(k for k, v in l["days"].items() if v > 0)
    if not days:
        return None
    return ("---\ntags: [trading, data, orderflow]\n---\n# Databento NQ order-flow pull\n\n"
            "- Schema: `trades` (aggressor side), GLBX.MDP3, NQ.c.0\n"
            "- Window: 09:30-10:30 ET each session, reduced to 5-minute bars (A/B volume, OHLC)\n"
            "- Sessions: %d, %s to %s\n- Spent: $%.2f of free credit\n"
            "- File (not in git): `data/orderflow_nyopen_5m_NQ.csv`\n"
            "- Related: [[nyopen-orderflow]] (the OHLCV-proxy study this data is meant to test properly)\n"
            % (len(days), days[0], days[-1], l["spent"]))


if __name__ == "__main__":
    main()
