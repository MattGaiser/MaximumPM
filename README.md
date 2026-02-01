# MaximumPM

AI-powered meeting transcript management and querying system. Turns your Zoom/Google Meet/Teams meetings into a searchable, queryable knowledge base.

## Features

- **Automatic Sync**: Pulls meeting recordings and transcripts from Recall.ai
- **Smart Search**: Semantic search across all your meeting transcripts
- **Natural Language Q&A**: Ask questions about your meetings in plain English
- **Meeting Summaries**: Auto-generated summaries with key decisions and action items
- **Action Item Tracking**: Extract and track action items across meetings
- **Claude Code Integration**: Use `/meetings` commands directly in Claude Code

## Architecture

```
┌─────────────────┐     ┌──────────────────┐     ┌─────────────────┐
│  Recall.ai API  │────▶│  Sync Pipeline   │────▶│  Local Storage  │
│  (recordings)   │     │  (chunking,      │     │  SQLite +       │
└─────────────────┘     │   embeddings)    │     │  LanceDB        │
                        └──────────────────┘     └─────────────────┘
                                                         │
                        ┌──────────────────┐            │
                        │  Claude Code     │◀───────────┘
                        │  /meetings skill │
                        └──────────────────┘
```

## Setup

### 1. Install Dependencies

```bash
cd /home/matthew/PycharmProjects/MaximumPM
pip install -e .
```

Or with the existing venv:

```bash
source .venv/bin/activate
pip install -r requirements.txt  # or pip install -e .
```

### 2. Configure Environment

Copy the example environment file and fill in your API keys:

```bash
cp .env.example .env
```

Edit `.env` with your credentials:

```env
# Required
RECALL_API_KEY=your_recall_api_key
RECALL_REGION=us-east-1  # or us-west-2, eu-central-1, ap-northeast-1
OPENAI_API_KEY=your_openai_api_key  # For embeddings

# Optional (for AI summaries and enrichment)
ANTHROPIC_API_KEY=your_anthropic_api_key
```

### 3. Set Up Recall.ai

1. Create account at [recall.ai](https://www.recall.ai/)
2. Get your API key from the dashboard
3. Connect your Google Calendar (optional, for automatic recording)

### 4. Verify Configuration

```bash
python meetings.py check
```

## Usage

### CLI Commands

```bash
# Sync meetings from Recall.ai
python meetings.py sync
python meetings.py sync --since 2025-01-01

# Search transcripts
python meetings.py search "pricing discussion"
python meetings.py search "roadmap" --date "this week"

# Ask questions
python meetings.py ask "What did we decide about Q2?"
python meetings.py ask "Who is responsible for the mobile app?" --date "last month"

# Generate summaries
python meetings.py summary "this week"
python meetings.py summary "January" --focus "product decisions"

# List meetings
python meetings.py list
python meetings.py list --date "last 7 days" --platform zoom

# View action items
python meetings.py actions
python meetings.py actions --assigned "John" --date "this week"

# Statistics
python meetings.py stats
```

### Claude Code Skill

Add to your Claude Code skills directory, then use:

```
/meetings sync
/meetings search "budget discussion"
/meetings ask "What were the key decisions from last week?"
/meetings summary "this week"
/meetings actions
/meetings list
/meetings stats
```

## Date Filters

The following natural language date filters are supported:

| Filter | Description |
|--------|-------------|
| `today` | Today only |
| `yesterday` | Yesterday only |
| `this week` | Monday to today |
| `last week` | Previous Monday to Sunday |
| `this month` | First of month to today |
| `last month` | Previous month |
| `last N days` | Last N days (e.g., "last 7 days") |
| `YYYY-MM-DD` | Specific date |
| `January`, `Feb`, etc. | Specific month |

## Project Structure

```
MaximumPM/
├── src/
│   ├── config.py           # Configuration management
│   ├── recall_client.py    # Recall.ai API client
│   ├── cli.py              # Command-line interface
│   ├── db/
│   │   ├── sqlite_store.py # Meeting metadata storage
│   │   └── vector_store.py # LanceDB vector storage
│   ├── pipeline/
│   │   ├── sync.py         # Sync orchestrator
│   │   ├── chunker.py      # Transcript chunking
│   │   ├── embeddings.py   # Embedding generation
│   │   └── enricher.py     # AI enrichment (summaries, actions)
│   └── query/
│       ├── search.py       # Search functionality
│       └── rag.py          # RAG Q&A engine
├── skill/
│   ├── skill.json          # Skill definition
│   ├── run.py              # Skill runner
│   └── handlers/           # Command handlers
├── data/
│   ├── meetings.db         # SQLite database
│   ├── vectors/            # LanceDB storage
│   └── transcripts/        # Raw transcript JSONs
├── .env                    # Environment variables (create from .env.example)
├── pyproject.toml          # Project dependencies
└── meetings.py             # Main entry point
```

## Cost Estimate

For ~6 hours of meetings per day, 20 days per month:

| Service | Cost |
|---------|------|
| Recall.ai recording | ~$60/mo |
| Recall.ai transcription | ~$18/mo |
| OpenAI embeddings | ~$2/mo |
| **Total** | **~$80/mo** |

## Troubleshooting

### "RECALL_API_KEY missing"

Make sure you've created a `.env` file with your Recall API key.

### "No meetings found"

1. Check that you have completed recordings in Recall.ai
2. Run `python meetings.py sync` to pull new meetings
3. Verify your Recall region matches your account

### Embeddings failing

Ensure your OpenAI API key is valid and has credits available.

## License

MIT
