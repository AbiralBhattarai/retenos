# Retenos

MCP server that turns your AI study sessions into flashcards and summaries, reviewed in a local spaced-repetition web app.

You study with Claude (or any MCP client). Retenos reads your material, remembers how far you got, saves the cards and summaries your agent writes, and schedules reviews so you keep what you learned.

## Features

- Reads PDF, EPUB, Word, Markdown, text and images, plus online videos through their captions.
- Tracks how far you studied, using printed page numbers, chapter titles or video timestamps.
- Handles long books by reading only the range you ask for, in chunks.
- Reuses earlier summaries, so "summarize up to page 30" after "up to page 17" only reads pages 18–30.
- Saves basic and cloze flashcards with the page and an exact quote from the source.
- Schedules reviews with [FSRS](https://github.com/open-spaced-repetition/py-fsrs) and shows each card's difficulty.
- Reviews in a local web UI, or in chat ("quiz me").
- Exports decks as a single offline HTML file to share with friends, or as Anki `.apkg`, CSV or JSON.
- Converts documents between PDF, Word, Markdown, text and images.
- Keeps all data on your machine in `~/.retenos`.

## Install

Retenos needs Python 3.11+. The easiest way to run it is with [uv](https://docs.astral.sh/uv/):

```bash
uvx retenos --version
```

Or install it with pip:

```bash
pip install retenos
```

### Claude Code

```bash
claude mcp add retenos -- uvx retenos
```

### Claude Desktop and other MCP clients

Add this to the client's MCP config (for Claude Desktop, `claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "retenos": {
      "command": "uvx",
      "args": ["retenos"]
    }
  }
}
```

## Usage

Talk to your agent normally:

- "Add `~/books/biology.pdf`. I studied up to page 17. Make flashcards."
- "Summarize chapter 3."
- "Add this lecture: https://www.youtube.com/watch?v=… I watched up to 25:00. Make cards."
- "Quiz me on my due cards."
- "Open my flashcards."
- "Export my biology deck as HTML so I can send it to a friend."
- "Convert `notes.md` to PDF."

The web UI runs at `http://127.0.0.1:8765` when the agent opens it, or start it yourself:

```bash
retenos ui
```

Convert files from the command line:

```bash
retenos convert notes.md pdf
retenos convert report.docx report.pdf
```

## Tools

| Tool | What it does |
|---|---|
| `add_document`, `add_video` | Add a local file or an online video |
| `list_documents`, `get_document`, `remove_document` | Manage the library |
| `read_section` | Read a range of pages, chapters or video segments in chunks |
| `set_progress`, `get_progress` | Track how far you studied |
| `save_flashcards` | Save basic or cloze cards with source and quote |
| `get_due_cards`, `record_review` | Quiz in chat |
| `save_summary`, `get_summaries` | Save and reuse summaries |
| `export_deck`, `import_deck` | Share decks (HTML, Anki, CSV, JSON) |
| `convert_document` | Convert between document formats |
| `open_ui` | Open the web UI |

Prompts: `make_flashcards`, `summarize`, `quiz_me`.

## Notes

- Scanned PDF pages are sent to the agent as images, so it can read them.
- Videos need captions; Retenos only downloads the captions, not the video.
- Word → PDF uses [LibreOffice](https://www.libreoffice.org/) when it is installed; otherwise formatting is simplified.
- PDF → Word keeps text and images but not the page layout.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `RETENOS_HOME` | `~/.retenos` | Where the database and exports are stored |
| `RETENOS_PORT` | `8765` | First port to try for the web UI |
| `RETENOS_SOFFICE` | auto | Path to LibreOffice's `soffice` |

## Development

```bash
git clone https://github.com/AbiralBhattarai/retenos
cd retenos
uv sync
uv run pytest
uv run ruff check .
```

Test the server with the MCP Inspector:

```bash
npx @modelcontextprotocol/inspector uv run retenos
```

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[GPL-3.0-or-later](LICENSE). The bundled web UI fonts (Barlow, Barlow Condensed, JetBrains Mono) are under the SIL Open Font License 1.1; see `src/retenos/web/static/fonts/`.
