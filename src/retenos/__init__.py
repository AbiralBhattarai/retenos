"""Retenos: turn AI study sessions into flashcards and summaries you keep."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("retenos")
except PackageNotFoundError:  # pragma: no cover - running from a source tree
    __version__ = "0.0.0"

__all__ = ["__version__"]
