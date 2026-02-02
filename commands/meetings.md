---
description: "AI-powered meeting transcript management"
argument-hint: "<command> [options]"
allowed-tools: ["Bash(source ${CLAUDE_PLUGIN_ROOT}/.venv/bin/activate && python ${CLAUDE_PLUGIN_ROOT}/skill/run.py:*)"]
---

# Meetings Skill

Execute the meetings command using the skill runner:

```!
source "${CLAUDE_PLUGIN_ROOT}/.venv/bin/activate" && python "${CLAUDE_PLUGIN_ROOT}/skill/run.py" $ARGUMENTS
```

## Available Commands

| Command | Description |
|---------|-------------|
| `setup` | Check setup status or configure API keys |
| `sync` | Sync new meetings from Recall.ai |
| `search <query>` | Search meeting transcripts |
| `ask <question>` | Ask a question about your meetings |
| `summary <period>` | Generate a summary for a time period |
| `actions` | List action items from meetings |
| `list` | List recent meetings |
| `participants` | List all meeting participants |
| `show <id>` | Show details for a specific meeting |
| `decisions` | Find decisions made in meetings |
| `stats` | Show meeting statistics |
| `auto-sync` | Manage automatic background syncing |

## Examples

```
/meetings sync
/meetings participants
/meetings list --participant "Sarah"
/meetings search "pricing" --date "this week"
/meetings ask "What did we decide about the roadmap?"
/meetings summary "last week"
```
