"""Pick the extractor for a file by its extension."""

from __future__ import annotations

from pathlib import Path

from retenos.errors import UnsupportedFormatError
from retenos.extract.base import Extractor
from retenos.extract.docx import DocxExtractor
from retenos.extract.epub import EpubExtractor
from retenos.extract.image import ImageExtractor
from retenos.extract.pdf import PdfExtractor
from retenos.extract.text import TextExtractor

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff"}
TEXT_EXTENSIONS = {".txt", ".md", ".markdown"}

_EXTRACTORS: dict[str, Extractor] = {
    ".pdf": PdfExtractor(),
    ".epub": EpubExtractor(),
    ".docx": DocxExtractor(),
    **{ext: TextExtractor() for ext in TEXT_EXTENSIONS},
    **{ext: ImageExtractor() for ext in IMAGE_EXTENSIONS},
}

SUPPORTED_EXTENSIONS = sorted(_EXTRACTORS)


def get_extractor(path: Path) -> Extractor:
    ext = path.suffix.lower()
    if ext not in _EXTRACTORS:
        raise UnsupportedFormatError(
            f"Unsupported file type '{ext or path.name}'. "
            f"Supported: {', '.join(SUPPORTED_EXTENSIONS)}."
        )
    return _EXTRACTORS[ext]


__all__ = ["IMAGE_EXTENSIONS", "SUPPORTED_EXTENSIONS", "Extractor", "get_extractor"]
