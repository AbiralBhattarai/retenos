"""Small Markdown block model shared by the PDF and Word writers."""

from __future__ import annotations

from dataclasses import dataclass, field

from markdown_it import MarkdownIt

# Inline runs are (text, bold, italic, code).
Run = tuple[str, bool, bool, bool]


@dataclass
class Block:
    kind: str  # heading, paragraph, bullet, number, code, quote, rule
    runs: list[Run] = field(default_factory=list)
    level: int = 0  # heading level or list depth
    text: str = ""  # raw text for code blocks


def _inline_runs(token) -> list[Run]:
    runs: list[Run] = []
    bold = italic = False
    for child in token.children or []:
        t = child.type
        if t == "strong_open":
            bold = True
        elif t == "strong_close":
            bold = False
        elif t == "em_open":
            italic = True
        elif t == "em_close":
            italic = False
        elif t == "code_inline":
            runs.append((child.content, bold, italic, True))
        elif t in {"softbreak", "hardbreak"}:
            runs.append(("\n" if t == "hardbreak" else " ", bold, italic, False))
        elif t == "text" or t == "html_inline":
            runs.append((child.content, bold, italic, False))
        elif t == "image":
            runs.append((child.content or "[image]", bold, italic, False))
    return runs


def parse_markdown(text: str) -> list[Block]:
    tokens = MarkdownIt("commonmark").enable("table").parse(text)
    blocks: list[Block] = []
    lists: list[str] = []
    in_quote = 0
    heading_level = 0
    for tok in tokens:
        t = tok.type
        if t == "heading_open":
            heading_level = int(tok.tag[1])
        elif t == "bullet_list_open":
            lists.append("bullet")
        elif t == "ordered_list_open":
            lists.append("number")
        elif t in {"bullet_list_close", "ordered_list_close"}:
            lists.pop()
        elif t == "blockquote_open":
            in_quote += 1
        elif t == "blockquote_close":
            in_quote -= 1
        elif t == "inline":
            runs = _inline_runs(tok)
            if heading_level:
                blocks.append(Block("heading", runs, heading_level))
                heading_level = 0
            elif lists:
                blocks.append(Block(lists[-1], runs, len(lists)))
            elif in_quote:
                blocks.append(Block("quote", runs))
            else:
                blocks.append(Block("paragraph", runs))
        elif t in {"fence", "code_block"}:
            blocks.append(Block("code", text=tok.content.rstrip("\n")))
        elif t == "hr":
            blocks.append(Block("rule"))
    return blocks


def plain_text(blocks: list[Block]) -> str:
    out = []
    for b in blocks:
        if b.kind == "code":
            out.append(b.text)
        elif b.kind == "rule":
            out.append("")
        else:
            line = "".join(r[0] for r in b.runs)
            prefix = "- " if b.kind == "bullet" else ""
            out.append(
                "  " * max(0, b.level - 1) * (b.kind in {"bullet", "number"}) + prefix + line
            )
    return "\n\n".join(out).strip() + "\n"
