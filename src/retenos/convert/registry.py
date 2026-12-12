"""Maps (source format, target format) to a converter function."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from retenos.convert import docx_out, image, office, pdf_out, text_out
from retenos.errors import ConversionError, NotFoundError, UnsupportedFormatError
from retenos.extract import IMAGE_EXTENSIONS


@dataclass(frozen=True)
class ConversionResult:
    path: Path
    note: str | None = None


# A converter writes `dst` and may return a note about what was lost.
Converter = Callable[..., str | None]

_CONVERTERS: dict[tuple[str, str], Converter] = {
    ("pdf", "txt"): text_out.pdf_to_text,
    ("pdf", "md"): text_out.pdf_to_markdown,
    ("pdf", "docx"): docx_out.pdf_to_docx,
    ("txt", "pdf"): pdf_out.text_to_pdf,
    ("md", "pdf"): pdf_out.markdown_to_pdf,
    ("txt", "docx"): docx_out.text_to_docx,
    ("md", "docx"): docx_out.markdown_to_docx,
    ("txt", "md"): text_out.copy_text,
    ("md", "txt"): text_out.markdown_to_text,
    ("docx", "txt"): text_out.docx_to_text,
    ("docx", "md"): text_out.docx_to_markdown,
    ("docx", "pdf"): office.docx_to_pdf,
    ("image", "pdf"): image.image_to_pdf,
    ("image", "docx"): image.image_to_docx,
    ("image", "txt"): image.image_to_text,
    ("image", "md"): image.image_to_text,
}

SUPPORTED = sorted(f"{a} -> {b}" for a, b in _CONVERTERS)


def _kind(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in IMAGE_EXTENSIONS:
        return "image"
    return {".markdown": "md", ".text": "txt"}.get(ext, ext.lstrip("."))


def _free_path(path: Path) -> Path:
    if not path.exists():
        return path
    for n in range(1, 1000):
        candidate = path.with_name(f"{path.stem} ({n}){path.suffix}")
        if not candidate.exists():
            return candidate
    raise ConversionError(f"Too many files named like {path.name}.")  # pragma: no cover


def convert(
    src: Path,
    output_format: str,
    dst: Path | None = None,
    *,
    text: str | None = None,
    overwrite: bool = False,
) -> ConversionResult:
    src = src.resolve()
    if not src.is_file():
        raise NotFoundError(f"File not found: {src}")
    target = output_format.lower().lstrip(".")
    target = {"word": "docx", "markdown": "md", "text": "txt"}.get(target, target)
    key = (_kind(src), target)
    if key not in _CONVERTERS:
        raise UnsupportedFormatError(
            f"Cannot convert {src.suffix or src.name} to {target}. "
            f"Supported: {', '.join(SUPPORTED)}."
        )
    dst = (dst or src.with_suffix(f".{target}")).resolve()
    if dst.suffix.lower() != f".{target}":
        dst = dst.with_suffix(f".{target}")
    if dst == src:
        raise ConversionError("The output path is the same as the input file.")
    if not overwrite:
        dst = _free_path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        note = _CONVERTERS[key](src, dst, text=text)
    except (ConversionError, UnsupportedFormatError):
        raise
    except Exception as exc:
        raise ConversionError(f"Conversion failed: {exc}") from exc
    return ConversionResult(dst, note)
