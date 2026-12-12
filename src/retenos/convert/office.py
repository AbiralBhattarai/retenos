"""Word to PDF through LibreOffice, with a simplified fallback."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from retenos.convert.pdf_out import markdown_text_to_pdf
from retenos.convert.text_out import docx_lines

_CANDIDATES = [
    "C:/Program Files/LibreOffice/program/soffice.exe",
    "C:/Program Files (x86)/LibreOffice/program/soffice.exe",
    "/Applications/LibreOffice.app/Contents/MacOS/soffice",
]


def find_soffice() -> str | None:
    if env := os.environ.get("RETENOS_SOFFICE"):
        return env
    for name in ("soffice", "libreoffice"):
        if found := shutil.which(name):
            return found
    return next((p for p in _CANDIDATES if Path(p).is_file()), None)


def docx_to_pdf(src: Path, dst: Path, **_) -> str | None:
    soffice = find_soffice()
    if soffice:
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(
                [soffice, "--headless", "--convert-to", "pdf", "--outdir", tmp, str(src)],
                check=True,
                capture_output=True,
                timeout=300,
            )
            shutil.move(str(Path(tmp) / f"{src.stem}.pdf"), dst)
        return None

    markdown = "\n".join(docx_lines(src, markdown=True))
    markdown_text_to_pdf(markdown, dst)
    return (
        "LibreOffice was not found, so formatting was simplified. Install LibreOffice "
        "for an exact copy."
    )
