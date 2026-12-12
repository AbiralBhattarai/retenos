# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Self-learners and students in equal measure: anyone studying long-form material (technical books, course PDFs, lecture videos) with an AI agent over many sessions. Neither group takes priority.

They meet Retenos in two places:
- **In chat with their agent** (Claude or any MCP client). This is where they add material, say how far they got, and ask for flashcards, summaries or a quiz.
- **In the local web UI**, which they open to review due cards, study a deck, reread summaries, edit cards and export decks.

## Product Purpose

Retenos helps people keep what they study. As an MCP server, it reads the user's material, remembers how far they got, stores the flashcards and summaries their agent writes, and schedules reviews with FSRS spaced repetition. Success means the user retains the material over time without hand-authoring cards.

## Positioning

- **The agent does the work.** You study by talking to your AI, and it writes the cards and summaries. The web UI is for reviewing and reading, not for authoring.
- **Sourced cards.** Every card carries its page or timestamp and an exact quote from the source, so it can be trusted and traced back.
- **Local and private.** All data stays on the user's machine in `~/.retenos`. There is no account and no cloud.
- **Remembers progress.** Retenos tracks how far the user has read and reuses earlier summaries, so a long book builds up across many sessions instead of being reprocessed.

## Operating Context

- Inputs: PDF, EPUB, Word, Markdown, text, images, and online videos (through their captions).
- Positions use the source's printed page labels (e.g. `xiii`, `17`), chapter titles from the table of contents, or video timestamps.
- The web UI runs on `127.0.0.1` (port 8765 by default). The agent opens it with `open_ui`, or the user runs `retenos ui`.
- Users can also review in chat ("quiz me"). The UI and chat reviews share the same schedule.
- Decks can be exported as one offline HTML file to share with friends, or as Anki `.apkg`, CSV or JSON.

## Capabilities and Constraints

- Card types: basic (front/back) and cloze (`{{c1::…}}`). Each card stores its source label and quote, and shows a difficulty label derived from FSRS (easy, medium, hard, new).
- Review grades: Again, Hard, Good, Easy.
- Summaries are Markdown, saved per range. Partial chunk summaries are hidden from the UI.
- **No build step:** the web UI is plain HTML/CSS/JS shipped inside the Python package and served by Starlette. There is no bundler and no npm dependency.
- **Works offline:** no CDN fonts, scripts or network calls. Every asset ships in the package.
- **Keyboard-first review:** reviewing and studying must be fully usable from the keyboard.
- Write requests to the local API require the per-launch token embedded in the page.

## Brand Commitments

- Name: Retenos.
- License: GPL-3.0-or-later.

## Evidence on Hand

- Real study content in the local library (e.g. *Designing Data-Intensive Applications*, with 81 cards and 2 summaries) can be used to verify layouts with real copy.
- There are no testimonials, user counts, benchmarks or press. Do not fabricate them.

## Product Principles

1. **Chat creates, the UI consolidates.** Authoring happens with the agent, and the UI is optimized for review, study and reading.
2. **Every claim traces to its source.** Keep page labels and quotes visible wherever cards and summaries appear.
3. **Your data, your machine.** Nothing leaves the device unless the user exports it.
4. **Progress compounds.** Surfaces should show where the user is and what comes next, across sessions.
5. **Hands stay on the keyboard.** Every study flow has a keyboard path.
