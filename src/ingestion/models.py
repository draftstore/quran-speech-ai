from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any

JUZ30_SLUGS: dict[int, str] = {
    78: "an-naba",
    79: "an-naziat",
    80: "abasa",
    81: "at-takwir",
    82: "al-infitar",
    83: "al-mutaffifin",
    84: "al-inshiqaq",
    85: "al-buruj",
    86: "at-tariq",
    87: "al-ala",
    88: "al-ghashiyah",
    89: "al-fajr",
    90: "al-balad",
    91: "ash-shams",
    92: "al-layl",
    93: "ad-duhaa",
    94: "ash-sharh",
    95: "at-tin",
    96: "al-alaq",
    97: "al-qadr",
    98: "al-bayyinah",
    99: "az-zalzalah",
    100: "al-adiyat",
    101: "al-qariah",
    102: "at-takathur",
    103: "al-asr",
    104: "al-humazah",
    105: "al-fil",
    106: "quraysh",
    107: "al-maun",
    108: "al-kawthar",
    109: "al-kafirun",
    110: "an-nasr",
    111: "al-masad",
    112: "al-ikhlas",
    113: "al-falaq",
    114: "an-nas",
}


def slugify(text: str) -> str:
    """Convert a reciter or surah name into a clean SEO/ML-friendly ASCII slug."""
    normalized = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    cleaned = re.sub(r"[^a-z0-9]+", "-", normalized.lower()).strip("-")
    return cleaned or "unknown"


def surah_slug(surah_num: int) -> str:
    return JUZ30_SLUGS.get(surah_num, f"surah-{surah_num:03d}")


def build_reciter_folder_name(reciter_id: str, reciter_name: str) -> str:
    prefix = f"{int(reciter_id):03d}" if reciter_id.isdigit() else slugify(reciter_id)
    return f"{prefix}_{slugify(reciter_name)}"


def build_surah_filename(surah_num: int, ext: str = ".mp3") -> str:
    clean_ext = ext if ext.startswith(".") else f".{ext}"
    return f"{surah_num:03d}_{surah_slug(surah_num)}{clean_ext}"


@dataclass(frozen=True)
class SurahTrackSpec:
    surah: int
    audio_url: str | None = None
    surah_name: str = ""


@dataclass(frozen=True)
class ReciterDiscovery:
    source_site: str
    source_url: str
    reciter_id: str
    reciter_name: str
    tracks: list[SurahTrackSpec] = field(default_factory=list)

    @property
    def folder_name(self) -> str:
        return build_reciter_folder_name(self.reciter_id, self.reciter_name)


@dataclass
class DownloadedSurahAsset:
    surah: int
    surah_slug: str
    filename: str
    audio_url: str | None
    size_bytes: int
    sha256: str
    status: str  # downloaded | skipped_existing | failed


@dataclass
class ReciterManifest:
    schema_version: str
    source_site: str
    source_url: str
    reciter_id: str
    reciter_name: str
    reciter_slug: str
    fetched_at_utc: str
    surah_range: list[int]
    assets: list[DownloadedSurahAsset] = field(default_factory=list)

    @classmethod
    def create(
        cls,
        discovery: ReciterDiscovery,
        start_surah: int,
        end_surah: int,
    ) -> ReciterManifest:
        return cls(
            schema_version="1.0.0",
            source_site=discovery.source_site,
            source_url=discovery.source_url,
            reciter_id=discovery.reciter_id,
            reciter_name=discovery.reciter_name,
            reciter_slug=slugify(discovery.reciter_name),
            fetched_at_utc=datetime.now(timezone.utc).isoformat(),
            surah_range=[start_surah, end_surah],
            assets=[],
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
