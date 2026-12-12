# Contributing

Thanks for helping improve Retenos.

## Setup

1. Install [uv](https://docs.astral.sh/uv/).
2. Clone the repo and run `uv sync`.
3. Run `uv run pytest` and `uv run ruff check .` before opening a pull request.

## Project layout

```
src/retenos/
  server.py     MCP tools and prompts
  service.py    application logic shared by the server, web UI and CLI
  db.py         SQLite storage
  scheduler.py  FSRS scheduling
  extract/      readers for each document type and for videos
  convert/      document format conversion
  export/       deck export and import
  web/          local web UI (Starlette API and static files)
tests/          pytest suite; test files are generated, not stored
```

## Guidelines

- Keep MCP tools thin; put logic in `service.py`.
- Raise `RetenosError` subclasses for problems the user or agent can fix; their messages are shown as-is.
- Never print to stdout from the server: stdout carries the MCP protocol.
- Add a test for each bug fix and feature.
- Only add dependencies with permissive licenses (MIT, BSD, Apache, LGPL).
- Add a line to `CHANGELOG.md` under "Unreleased".

## Releasing

1. Update `version` in `pyproject.toml` and move the changelog entries under the new version.
2. Tag the commit `vX.Y.Z` and push the tag. The publish workflow uploads to PyPI.
