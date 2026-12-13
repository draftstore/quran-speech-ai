from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path
from typing import Any

from src.ingestion.adapters.quran_com import QuranComAdapter
from src.ingestion.base import BaseReciterAdapter
from src.ingestion.models import (
    DownloadedSurahAsset,
    ReciterManifest,
    SurahTrackSpec,
    build_surah_filename,
    surah_slug,
)

ADAPTER_REGISTRY: list[BaseReciterAdapter] = [
    QuranComAdapter(),
]


def resolve_adapter(url: str) -> BaseReciterAdapter:
    for adapter in ADAPTER_REGISTRY:
        if adapter.can_handle(url):
            return adapter
    raise ValueError(f"No ingestion adapter registered for URL: {url}")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


async def _download_direct(
    context: Any,
    audio_url: str,
    dest_path: Path,
    retries: int = 3,
) -> bool:
    tmp_path = dest_path.with_suffix(dest_path.suffix + ".part")
    for attempt in range(1, retries + 1):
        try:
            resp = await context.request.get(audio_url, timeout=90_000)
            if resp.ok:
                data = await resp.body()
                if len(data) > 1024:
                    tmp_path.write_bytes(data)
                    tmp_path.replace(dest_path)
                    return True
        except Exception:
            pass
        if attempt < retries:
            await asyncio.sleep(1.5 * attempt)
    tmp_path.unlink(missing_ok=True)
    return False


async def ingest_reciter_url(
    url: str,
    output_root: Path,
    start_surah: int = 78,
    end_surah: int = 114,
    concurrency: int = 4,
    headless: bool = True,
) -> ReciterManifest:
    from playwright.async_api import async_playwright

    adapter = resolve_adapter(url)
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=headless)
        context = await browser.new_context(accept_downloads=True)
        page = await context.new_page()

        discovery = await adapter.discover(page, url, start_surah, end_surah)
        reciter_dir = output_root / discovery.folder_name
        reciter_dir.mkdir(parents=True, exist_ok=True)

        manifest = ReciterManifest.create(discovery, start_surah, end_surah)
        sem = asyncio.Semaphore(max(1, concurrency))

        async def _process_track(track: SurahTrackSpec) -> DownloadedSurahAsset:
            filename = build_surah_filename(track.surah, ext=".mp3")
            dest_path = reciter_dir / filename
            s_slug = surah_slug(track.surah)

            if dest_path.exists() and dest_path.stat().st_size > 1024:
                return DownloadedSurahAsset(
                    surah=track.surah,
                    surah_slug=s_slug,
                    filename=filename,
                    audio_url=track.audio_url,
                    size_bytes=dest_path.stat().st_size,
                    sha256=sha256_file(dest_path),
                    status="skipped_existing",
                )

            ok = False
            if track.audio_url:
                async with sem:
                    ok = await _download_direct(context, track.audio_url, dest_path)

            if not ok:
                ok = await adapter.fallback_download_via_dom(page, track.surah, dest_path)

            if ok and dest_path.exists():
                return DownloadedSurahAsset(
                    surah=track.surah,
                    surah_slug=s_slug,
                    filename=filename,
                    audio_url=track.audio_url,
                    size_bytes=dest_path.stat().st_size,
                    sha256=sha256_file(dest_path),
                    status="downloaded",
                )

            return DownloadedSurahAsset(
                surah=track.surah,
                surah_slug=s_slug,
                filename=filename,
                audio_url=track.audio_url,
                size_bytes=0,
                sha256="",
                status="failed",
            )

        assets = await asyncio.gather(*(_process_track(t) for t in discovery.tracks))
        manifest.assets = sorted(assets, key=lambda a: a.surah)

        manifest_path = reciter_dir / "manifest.json"
        manifest_path.write_text(
            json.dumps(manifest.to_dict(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        await browser.close()
        return manifest
