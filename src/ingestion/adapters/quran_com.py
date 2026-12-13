from __future__ import annotations

import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from src.ingestion.base import BaseReciterAdapter
from src.ingestion.models import ReciterDiscovery, SurahTrackSpec, surah_slug


class QuranComAdapter(BaseReciterAdapter):
    """Resilient Playwright adapter for quran.com/reciters/<id> pages."""

    site_name = "quran.com"

    def can_handle(self, url: str) -> bool:
        host = (urlparse(url).hostname or "").lower()
        return host.endswith("quran.com") and "/reciters/" in urlparse(url).path

    @staticmethod
    def extract_reciter_id(url: str) -> str:
        match = re.search(r"/reciters/(\d+)", urlparse(url).path)
        return match.group(1) if match else "0"

    async def discover(
        self,
        page: Any,
        url: str,
        start_surah: int,
        end_surah: int,
    ) -> ReciterDiscovery:
        reciter_id = self.extract_reciter_id(url)
        captured_urls: dict[int, str] = {}

        async def _on_response(response: Any) -> None:
            r_url = response.url
            if "audio_files" not in r_url and "chapter_recitations" not in r_url:
                return
            try:
                data = await response.json()
            except Exception:
                return
            files = data.get("audio_files", []) if isinstance(data, dict) else []
            for item in files:
                ch = item.get("chapter_id")
                a_url = item.get("audio_url")
                if isinstance(ch, int) and isinstance(a_url, str) and a_url:
                    captured_urls[ch] = a_url

        page.on("response", _on_response)
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=30_000)
            await page.wait_for_selector("h1", timeout=8_000)
        except Exception:
            pass

        reciter_name = await self._extract_reciter_name(page, reciter_id)

        # Tier 2: Query Quran.com QDC audio endpoint directly via browser context
        if not captured_urls and reciter_id.isdigit():
            api_url = (
                f"https://api.qurancdn.com/api/qdc/audio/reciters/{reciter_id}/audio_files"
                "?fields=chapter_id,audio_url"
            )
            try:
                resp = await page.context.request.get(api_url, timeout=30_000)
                if resp.ok:
                    payload = await resp.json()
                    for item in payload.get("audio_files", []):
                        ch = item.get("chapter_id")
                        a_url = item.get("audio_url")
                        if isinstance(ch, int) and isinstance(a_url, str) and a_url:
                            captured_urls[ch] = a_url
            except Exception:
                pass

        tracks = [
            SurahTrackSpec(
                surah=s,
                audio_url=captured_urls.get(s),
                surah_name=surah_slug(s),
            )
            for s in range(start_surah, end_surah + 1)
        ]
        return ReciterDiscovery(
            source_site=self.site_name,
            source_url=url,
            reciter_id=reciter_id,
            reciter_name=reciter_name,
            tracks=tracks,
        )

    async def _extract_reciter_name(self, page: Any, reciter_id: str) -> str:
        for selector in ("h1", "[data-testid='reciter-name']"):
            loc = page.locator(selector).first
            try:
                if await loc.count() > 0:
                    text = (await loc.inner_text(timeout=3_000)).strip()
                    if text:
                        return text
            except Exception:
                continue

        # Fallback: parse aria-label like "সূরা শুনুন An-Naba দ্বারা Sa`ud ash-Shuraym"
        try:
            aria = await page.locator("a[href*='/reciters/'][aria-label]").first.get_attribute(
                "aria-label", timeout=3_000
            )
            if aria:
                for sep in ("দ্বারা ", " by "):
                    if sep in aria:
                        return aria.split(sep, 1)[1].strip()
        except Exception:
            pass

        return f"reciter-{reciter_id}"

    async def fallback_download_via_dom(
        self,
        page: Any,
        surah: int,
        dest_path: Path,
    ) -> bool:
        """Tier 3: Hash-independent DOM selector clicking download button via Playwright."""
        icon_code = f"{surah:03d}"
        row = page.locator(f"[role='button']:has([data-chapter-icon='{icon_code}'])").first
        if await row.count() == 0:
            return False

        dl_btn = row.locator("button[aria-label*='ডাউনলোড'], button[aria-label*='Download']").first
        if await dl_btn.count() == 0:
            return False

        tmp_path = dest_path.with_suffix(dest_path.suffix + ".part")
        async with page.expect_download(timeout=60_000) as dl_info:
            await dl_btn.click()
        download = await dl_info.value
        await download.save_as(str(tmp_path))
        tmp_path.replace(dest_path)
        return dest_path.exists() and dest_path.stat().st_size > 1024
