"""Images: a single unit that the agent reads visually."""

from __future__ import annotations

import io
from collections.abc import Iterable
from pathlib import Path

from PIL import Image

from retenos.models import DocumentIndex, UnitContent, UnitInfo

MAX_SIDE = 1600


def image_png(path: Path, max_side: int = MAX_SIDE) -> bytes:
    """Load an image, shrink it to a sensible size and return PNG bytes."""
    with Image.open(path) as img:
        img = img.convert("RGB") if img.mode not in {"RGB", "L"} else img.copy()
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


class ImageExtractor:
    def index(self, path: Path) -> DocumentIndex:
        return DocumentIndex("image", path.stem, [UnitInfo(0, "1", path.name)])

    def extract(self, path: Path, indices: Iterable[int]) -> dict[int, UnitContent]:
        return {i: UnitContent("", is_image=True) for i in indices if i == 0}
