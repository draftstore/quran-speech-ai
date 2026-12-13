from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from src.ingestion.models import ReciterDiscovery


class BaseReciterAdapter(ABC):
    """Extensible interface for fetching Quran recitations from any website."""

    site_name: str = "generic"

    @abstractmethod
    def can_handle(self, url: str) -> bool:
        """Return True if this adapter supports the given URL."""

    @abstractmethod
    async def discover(
        self,
        page: Any,
        url: str,
        start_surah: int,
        end_surah: int,
    ) -> ReciterDiscovery:
        """Navigate/inspect the reciter page and return reciter metadata + surah tracks."""

    async def fallback_download_via_dom(
        self,
        page: Any,
        surah: int,
        dest_path: Path,
    ) -> bool:
        """Optional DOM click fallback if direct audio URLs are unavailable."""
        return False
