from __future__ import annotations

import pytest

from src.ingestion.adapters.quran_com import QuranComAdapter
from src.ingestion.downloader import resolve_adapter
from src.ingestion.models import (
    ReciterDiscovery,
    ReciterManifest,
    build_reciter_folder_name,
    build_surah_filename,
    slugify,
)


def test_seo_ml_naming_conventions() -> None:
    assert slugify("Sa`ud ash-Shuraym") == "sa-ud-ash-shuraym"
    assert build_reciter_folder_name("4", "Abu Bakr al-Shatri") == "004_abu-bakr-al-shatri"
    assert build_surah_filename(78) == "078_an-naba.mp3"
    assert build_surah_filename(114) == "114_an-nas.mp3"


def test_quran_com_adapter_routing_and_id_extraction() -> None:
    adapter = resolve_adapter("https://quran.com/bn/reciters/160")
    assert isinstance(adapter, QuranComAdapter)
    assert QuranComAdapter.extract_reciter_id("https://quran.com/bn/reciters/175") == "175"

    with pytest.raises(ValueError, match="No ingestion adapter"):
        resolve_adapter("https://example.com/unknown")


def test_manifest_creation() -> None:
    disc = ReciterDiscovery(
        source_site="quran.com",
        source_url="https://quran.com/bn/reciters/4",
        reciter_id="4",
        reciter_name="Abu Bakr al-Shatri",
    )
    manifest = ReciterManifest.create(disc, 78, 114)
    data = manifest.to_dict()
    assert data["reciter_slug"] == "abu-bakr-al-shatri"
    assert data["surah_range"] == [78, 114]
