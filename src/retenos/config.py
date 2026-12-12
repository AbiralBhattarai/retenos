"""Runtime settings, read from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_PORT = 8765


@dataclass(frozen=True)
class Settings:
    home: Path
    port: int = DEFAULT_PORT

    @property
    def db_path(self) -> Path:
        return self.home / "retenos.db"

    @property
    def exports_dir(self) -> Path:
        return self.home / "exports"

    @classmethod
    def from_env(cls) -> Settings:
        home = Path(os.environ.get("RETENOS_HOME") or Path.home() / ".retenos").expanduser()
        port = int(os.environ.get("RETENOS_PORT") or DEFAULT_PORT)
        home.mkdir(parents=True, exist_ok=True)
        return cls(home=home, port=port)
