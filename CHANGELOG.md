# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.2]

### Changed
- Running `retenos` directly in a terminal now prints a short note to stderr saying the server is waiting for an MCP client, and Ctrl+C exits without a traceback. Output to MCP clients is unchanged.

## [0.1.1]

### Changed
- Reads and summaries without a range now cover only the main content. Front matter (cover, contents, preface, acknowledgements) and back matter (index, bibliography, notes) are skipped. Detection uses the table of contents, section titles and roman-numeral page labels. Pass an explicit `start`/`end` to include them.
- `get_document` reports the detected `main_content` range, and `read_section` says what it skipped.

## [0.1.0]

### Added
- MCP server with tools for documents, videos, progress, flashcards, summaries, quizzes, exports and conversion.
- PDF, EPUB, Word, Markdown, text and image support, with printed page labels and scanned-page images.
- Video support through captions (YouTube and other sites supported by yt-dlp).
- FSRS spaced-repetition scheduling with per-card and per-document difficulty.
- Local web UI for reviewing cards, reading summaries and exporting decks.
- Deck export to a shareable offline HTML file, Anki `.apkg`, CSV and JSON; deck import.
- Document conversion between PDF, Word, Markdown, text and images.
