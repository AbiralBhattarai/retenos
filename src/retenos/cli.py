"""Command line entry point."""

from __future__ import annotations

import argparse
import contextlib
import sys

from retenos import __version__

_STDIO_HINT = (
    f"retenos {__version__}: MCP server running on stdio, waiting for a client.\n"
    "Add it to your MCP client (e.g. `claude mcp add retenos -- uvx retenos`).\n"
    "Run `retenos ui` for the web app, or `retenos --help` for other commands.\n"
    "Press Ctrl+C to exit."
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="retenos", description="MCP server that turns study sessions into flashcards."
    )
    parser.add_argument("--version", action="version", version=f"retenos {__version__}")
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("serve", help="run the MCP server over stdio (default)")
    ui = sub.add_parser("ui", help="open the web UI")
    ui.add_argument("--no-browser", action="store_true", help="do not open a browser")
    convert = sub.add_parser("convert", help="convert a document, e.g. notes.md notes.pdf")
    convert.add_argument("input")
    convert.add_argument("output", help="output file, or just a format: pdf, docx, txt, md")
    convert.add_argument("--overwrite", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command in (None, "serve"):
        from retenos.server import run_stdio

        if sys.stdin.isatty():
            # stdout carries the MCP protocol, so the hint goes to stderr.
            print(_STDIO_HINT, file=sys.stderr)
        with contextlib.suppress(KeyboardInterrupt):
            run_stdio()
        return 0

    from retenos.errors import RetenosError
    from retenos.service import Retenos

    if args.command == "ui":
        from retenos.web import serve_forever

        with contextlib.suppress(KeyboardInterrupt):
            serve_forever(Retenos(), open_browser=not args.no_browser)
        return 0

    if args.command == "convert":
        from pathlib import Path

        from retenos.convert import convert

        out = Path(args.output)
        fmt, dst = (args.output, None) if not out.suffix else (out.suffix, out)
        try:
            result = convert(Path(args.input), fmt, dst, overwrite=args.overwrite)
        except RetenosError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        print(result.path)
        if result.note:
            print(result.note, file=sys.stderr)
        return 0
    return 2  # pragma: no cover


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
