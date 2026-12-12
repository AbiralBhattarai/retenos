"""End-to-end tests through a real MCP client connected in-process."""

import pytest
from mcp import Client

import retenos.server as server
from retenos.service import Retenos


@pytest.fixture
def mcp_server(app: Retenos, monkeypatch):
    monkeypatch.setattr(server, "_service", app)
    return server.mcp


def text_of(result) -> str:
    return "".join(getattr(c, "text", "") for c in result.content)


async def test_lists_tools_and_prompts(mcp_server):
    async with Client(mcp_server) as client:
        tools = {t.name for t in (await client.list_tools()).tools}
        assert {"add_document", "add_video", "read_section", "save_flashcards", "open_ui"} <= tools
        prompts = {p.name for p in (await client.list_prompts()).prompts}
        assert prompts == {"make_flashcards", "summarize", "quiz_me"}


async def test_study_flow(mcp_server, pdf_file):
    async with Client(mcp_server) as client:
        added = await client.call_tool("add_document", {"path": str(pdf_file)})
        assert not added.is_error and '"unit_count": 8' in text_of(added)
        await client.call_tool("set_progress", {"doc_id": 1, "up_to": "2"})
        read = await client.call_tool("read_section", {"doc_id": 1, "start": "1", "end": "2"})
        assert "=== page 1 ===" in text_of(read)
        saved = await client.call_tool(
            "save_flashcards",
            {
                "doc_id": 1,
                "cards": [
                    {"front": "What makes ATP?", "back": "Mitochondria", "unit": "1"},
                    {
                        "front": "The {{c1::mitochondria}} make ATP.",
                        "quote": "Mitochondria produce ATP",
                    },
                ],
            },
        )
        assert '"saved": 2' in text_of(saved)
        due = await client.call_tool("get_due_cards", {"doc_id": 1})
        assert "What makes ATP?" in text_of(due)
        reviewed = await client.call_tool("record_review", {"card_id": 1, "grade": "good"})
        assert "difficulty_label" in text_of(reviewed)
        summary = await client.call_tool(
            "save_summary", {"doc_id": 1, "markdown": "# Notes", "start": "1", "end": "2"}
        )
        assert not summary.is_error


async def test_scanned_pages_come_back_as_image_content(mcp_server, pdf_factory):
    path = pdf_factory("scan.pdf", pages=2, scanned=(1,))
    async with Client(mcp_server) as client:
        await client.call_tool("add_document", {"path": str(path)})
        read = await client.call_tool("read_section", {"doc_id": 1})
        kinds = [c.type for c in read.content]
        assert kinds == ["text", "image"]


async def test_user_errors_reach_the_agent(mcp_server, tmp_path):
    async with Client(mcp_server) as client:
        result = await client.call_tool("add_document", {"path": str(tmp_path / "missing.pdf")})
        assert result.is_error and "File not found" in text_of(result)
        result = await client.call_tool("get_progress", {"doc_id": 42})
        assert result.is_error and "No document with id 42" in text_of(result)


async def test_prompt_mentions_cursor(mcp_server):
    async with Client(mcp_server) as client:
        prompt = await client.get_prompt("make_flashcards", {"doc_id": "1", "end": "17"})
        assert "next_cursor" in prompt.messages[0].content.text
