"""MCP server: tools and prompts the agent uses to study with Retenos."""

from __future__ import annotations

import functools
from collections.abc import Callable
from typing import Any, Literal, TypeVar

import anyio.to_thread
from mcp.server.mcpserver import Context, Image, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, Field

from retenos import __version__
from retenos.errors import RetenosError
from retenos.service import Retenos

T = TypeVar("T")

INSTRUCTIONS = """\
Retenos helps the user keep what they study. It stores documents, reading progress, flashcards
and summaries locally, and shows them in a web UI with spaced-repetition review.

Workflow:
1. add_document(path) for a local file, or add_video(url) for an online video. Note the id.
2. When the user says how far they got, call set_progress.
3. Read with read_section. Large ranges come back in pieces: repeat the call with next_cursor
   until it says "End of range". Never ask for a whole book at once if the user named a range.
4. Flashcards: write atomic cards (one fact each), with the unit label and a short exact quote
   from the source, then save_flashcards. Save after each chunk you read.
5. Summaries: first call get_summaries for the range and reuse what is already covered. Summarize
   only the missing parts, saving each with partial=true, then save the combined summary.
6. open_ui gives the user a link to review cards and read summaries.
7. To quiz the user in chat: get_due_cards, ask one front at a time, judge the answer, and call
   record_review with again/hard/good/easy.
Page references use the document's printed labels (e.g. "xii" or "17"), timestamps for videos
(e.g. "12:30"), or a TOC title.
Without start/end, reads and summaries cover the main content only: front matter (cover,
contents, preface) and back matter (index, bibliography) are skipped. get_document shows the
main_content range; pass an explicit start/end to include the rest.
"""

mcp = MCPServer(name="retenos", version=__version__, instructions=INSTRUCTIONS)
_service: Retenos | None = None


def service() -> Retenos:
    global _service
    if _service is None:
        _service = Retenos()
    return _service


async def run(fn: Callable[..., T], *args: Any, **kwargs: Any) -> T:
    """Run blocking service code in a worker thread and turn user errors into tool errors."""
    try:
        return await anyio.to_thread.run_sync(functools.partial(fn, *args, **kwargs))
    except RetenosError as exc:
        raise ToolError(str(exc)) from exc


class Flashcard(BaseModel):
    front: str = Field(description="Question, or cloze text with {{c1::answer}} markers.")
    back: str = Field("", description="Answer. Required for basic cards; optional extra for cloze.")
    type: Literal["basic", "cloze"] | None = Field(
        None, description="Defaults to cloze when front has {{c1::...}}, otherwise basic."
    )
    unit: str | None = Field(None, description="Page/section label or timestamp the fact is from.")
    quote: str = Field("", description="Short exact quote from the source that supports the card.")


# --- documents -------------------------------------------------------------


@mcp.tool(structured_output=False)
async def add_document(path: str, ctx: Context) -> dict:
    """Add a local file (PDF, EPUB, Word, Markdown, text or image) to the library.

    Returns its id, how it is split into units (pages, chapters or sections) and its table of
    contents. Adding the same file again returns the existing document.
    """
    await ctx.report_progress(0, 1, "Indexing document")
    result = await run(service().add_document, path)
    await ctx.report_progress(1, 1, "Done")
    return result


@mcp.tool(structured_output=False)
async def add_video(url: str, ctx: Context, language: str = "en") -> dict:
    """Add an online video (YouTube and most video sites) using its captions.

    The transcript is split into timestamped segments, or the video's own chapters.
    Only captions are downloaded, not the video.
    """
    await ctx.report_progress(0, 1, "Fetching captions")
    result = await run(service().add_video, url, language)
    await ctx.report_progress(1, 1, "Done")
    return result


@mcp.tool(structured_output=False)
async def list_documents() -> list[dict]:
    """List the library with progress, card counts, due cards and difficulty."""
    return await run(service().list_documents)


@mcp.tool(structured_output=False)
async def get_document(doc_id: int) -> dict:
    """Show a document's units, table of contents and progress."""
    return await run(service().describe, doc_id)


@mcp.tool(structured_output=False)
async def remove_document(doc_id: int) -> dict:
    """Delete a document with its cards and summaries. The file itself is not touched."""
    return await run(service().remove_document, doc_id)


@mcp.tool(structured_output=False)
async def read_section(
    doc_id: int, start: str | None = None, end: str | None = None, cursor: str | None = None
) -> list[str | Image]:
    """Read the text of a range of units, about 8k tokens per call.

    start/end are labels ('17', 'xii'), timestamps ('12:30'), TOC titles or positions; they
    default to the main content, skipping front matter (preface, contents) and back matter
    (index, bibliography). Scanned pages come back as images to read visually.
    If the result says more text remains, call again with the same range and the given cursor.
    """
    section = await run(service().read_section, doc_id, start, end, cursor)
    content: list[str | Image] = [f"{section.header}\n\n{section.body}"]
    content += [Image(data=png, format="png") for _, png in section.images]
    return content


# --- progress --------------------------------------------------------------


@mcp.tool(structured_output=False)
async def set_progress(doc_id: int, up_to: str) -> dict:
    """Record how far the user has studied, e.g. up_to='17' or '12:30' or 'Chapter 3'."""
    return await run(service().set_progress, doc_id, up_to)


@mcp.tool(structured_output=False)
async def get_progress(doc_id: int) -> dict:
    """Return how far the user has studied a document."""
    return await run(service().get_progress, doc_id)


# --- flashcards ------------------------------------------------------------


@mcp.tool(structured_output=False)
async def save_flashcards(doc_id: int, cards: list[Flashcard]) -> dict:
    """Save flashcards for a document. Cards with a front that already exists are skipped."""
    return await run(service().save_flashcards, doc_id, [c.model_dump() for c in cards])


@mcp.tool(structured_output=False)
async def get_due_cards(doc_id: int | None = None, limit: int = 10) -> dict:
    """Cards due for review now, most overdue first, with their difficulty.

    Use this to quiz the user in chat. Show only the front; keep the back to check the answer.
    """
    return await run(service().get_due_cards, doc_id, limit)


@mcp.tool(structured_output=False)
async def record_review(card_id: int, grade: Literal["again", "hard", "good", "easy"]) -> dict:
    """Record how well the user recalled a card. Returns when it is due next and its difficulty."""
    return await run(service().record_review, card_id, grade)


# --- summaries -------------------------------------------------------------


@mcp.tool(structured_output=False)
async def save_summary(
    doc_id: int,
    markdown: str,
    start: str | None = None,
    end: str | None = None,
    title: str | None = None,
    partial: bool = False,
) -> dict:
    """Save a Markdown summary for a range (a page, chapters, or the whole document).

    Use partial=true for chunk summaries of a long range; they are reused later but hidden
    from the UI list. Without start/end the range is the main content (no preface or index).
    """
    return await run(service().save_summary, doc_id, markdown, start, end, title, partial)


@mcp.tool(structured_output=False)
async def get_summaries(doc_id: int, start: str | None = None, end: str | None = None) -> dict:
    """Saved summaries that overlap a range, plus which parts are covered and which are missing.

    Without start/end the range is the main content, skipping front and back matter.
    """
    return await run(service().get_summaries, doc_id, start, end)


# --- sharing and conversion ------------------------------------------------


@mcp.tool(structured_output=False)
async def export_deck(
    doc_id: int,
    format: Literal["html", "apkg", "csv", "json"] = "html",
    output_path: str | None = None,
) -> dict:
    """Export a document's cards. 'html' is one file a friend can open offline and study."""
    return await run(service().export_deck, doc_id, format, output_path)


@mcp.tool(structured_output=False)
async def import_deck(path: str) -> dict:
    """Import a shared Retenos deck (.json, or the .html file a friend sent)."""
    return await run(service().import_deck, path)


@mcp.tool(structured_output=False)
async def convert_document(
    input_path: str,
    output_format: Literal["pdf", "docx", "txt", "md"],
    ctx: Context,
    output_path: str | None = None,
    text: str | None = None,
    overwrite: bool = False,
) -> dict:
    """Convert between PDF, Word, Markdown, text and images.

    Supported: pdf->txt/md/docx, txt/md->pdf/docx, docx->txt/md/pdf, image->pdf/docx/txt/md.
    For image->txt/md (and editable text in image->docx), read the image yourself and pass
    its text in `text`. Existing files are not overwritten unless overwrite=true.
    """
    await ctx.report_progress(0, 1, "Converting")
    result = await run(service().convert, input_path, output_format, output_path, text, overwrite)
    await ctx.report_progress(1, 1, "Done")
    return result


@mcp.tool(structured_output=False)
async def open_ui(open_browser: bool = True) -> dict:
    """Start the local web UI (if needed) and return its URL."""
    from retenos.web import ensure_ui

    url = await anyio.to_thread.run_sync(ensure_ui, service(), open_browser)
    return {"url": url}


# --- prompts ---------------------------------------------------------------


@mcp.prompt()
def make_flashcards(doc_id: int, start: str = "", end: str = "") -> str:
    """Create flashcards for a range of a document."""
    rng = f"from {start or 'the start'} to {end or 'the end'}"
    return f"""Make flashcards for document {doc_id}, {rng}.
1. Call read_section(doc_id={doc_id}, start={start!r}, end={end!r}); keep calling with
   next_cursor until the range ends.
2. After each chunk, write cards and call save_flashcards right away:
   - One fact per card. Prefer "why" and "how" questions over trivia.
   - Use cloze cards ({{{{c1::term}}}}) for definitions, lists and key terms.
   - Set unit to the page/section label and quote to a short exact sentence from the text.
   - Skip front and back matter: cover, copyright, contents, preface, acknowledgements,
     references and index.
3. Tell the user how many cards were saved and offer the review link from open_ui."""


@mcp.prompt()
def summarize(doc_id: int, start: str = "", end: str = "") -> str:
    """Summarize a range of a document, reusing earlier summaries."""
    rng = f"from {start or 'the start'} to {end or 'the end'}"
    return f"""Summarize document {doc_id}, {rng}.
1. Call get_summaries(doc_id={doc_id}, start={start!r}, end={end!r}). Reuse what is covered.
2. For each missing range, read it with read_section (follow next_cursor) and save a chunk
   summary with save_summary(..., partial=true) every ~8k tokens.
3. Combine the chunk summaries into one final summary: key ideas, definitions, how ideas
   connect, and open questions. Save it with save_summary(partial=false) for the full range.
4. Show the user the summary and the open_ui link."""


@mcp.prompt()
def quiz_me(doc_id: int | None = None) -> str:
    """Quiz the user in chat on cards that are due."""
    target = f"doc_id={doc_id}" if doc_id is not None else "all documents"
    return f"""Quiz me on my due flashcards ({target}).
1. Call get_due_cards({"doc_id=" + str(doc_id) if doc_id is not None else ""}).
2. Ask one card at a time. Show only the front (hide cloze answers as [...]).
3. After I answer, tell me if I was right, show the back and quote, and call record_review:
   again = wrong, hard = right with effort, good = right, easy = instant.
4. Mention the card's difficulty when it is hard. Stop when no cards are due."""


def run_stdio() -> None:
    mcp.run("stdio")
