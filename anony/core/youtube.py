# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


import os
import re
import yt_dlp
import random
import asyncio
import time
import aiohttp
from pathlib import Path

from py_yt import Playlist, VideosSearch

from anony import config, logger
from anony.helpers import NexGenApi, Track, utils


class YouTube:
    def __init__(self):
        self.api = None
        self.download_locks: dict[str, asyncio.Lock] = {}
        self.stream_locks: dict[str, asyncio.Lock] = {}
        self.stream_cache: dict[tuple[str, bool], tuple[float, str]] = {}
        self.fifo_processes: dict[str, asyncio.subprocess.Process] = {}
        self.search_cache: dict[tuple[str, bool], tuple[float, Track]] = {}
        self.base = "https://www.youtube.com/watch?v="
        self.cookies = []
        self.checked = False
        self.cookie_dir = "anony/cookies"
        self.warned = False
        self.regex = re.compile(
            r"(https?://)?(www\.|m\.|music\.)?"
            r"(youtube\.com/(watch\?v=|shorts/|playlist\?list=)|youtu\.be/)"
            r"([A-Za-z0-9_-]{11}|PL[A-Za-z0-9_-]+)([&?][^\s]*)?"
        )
        self.iregex = re.compile(
            r"https?://(?:www\.|m\.|music\.)?(?:youtube\.com|youtu\.be)"
            r"(?!/(watch\?v=[A-Za-z0-9_-]{11}|shorts/[A-Za-z0-9_-]{11}"
            r"|playlist\?list=PL[A-Za-z0-9_-]+|[A-Za-z0-9_-]{11}))\S*"
        )
        if config.API_URL and config.VIDEO_API_URL and config.API_KEY:
            self.api = NexGenApi(
                config.API_URL,
                config.API_KEY,
                config.VIDEO_API_URL
            )

    def get_cookies(self):
        if not self.checked:
            for file in os.listdir(self.cookie_dir):
                if file.endswith(".txt"):
                    self.cookies.append(f"{self.cookie_dir}/{file}")
            self.checked = True
        if not self.cookies:
            if not self.warned:
                self.warned = True
                logger.warning("Cookies are missing; downloads might fail.")
            return None
        return random.choice(self.cookies)

    async def save_cookies(self, urls: list[str]) -> None:
        logger.info("Saving cookies from urls...")
        async with aiohttp.ClientSession() as session:
            for url in urls:
                name = url.split("/")[-1]
                link = "https://batbin.me/raw/" + name
                async with session.get(link) as resp:
                    resp.raise_for_status()
                    with open(f"{self.cookie_dir}/{name}.txt", "wb") as fw:
                        fw.write(await resp.read())
        logger.info(f"Cookies saved in {self.cookie_dir}.")

    def valid(self, url: str) -> bool:
        return bool(re.match(self.regex, url))

    def invalid(self, url: str) -> bool:
        return bool(re.match(self.iregex, url))

    async def search(self, query: str, m_id: int, video: bool = False) -> Track | None:
        cache_key = (query.strip().lower(), video)
        cached = self.search_cache.get(cache_key)
        if cached and time.monotonic() - cached[0] < 300:
            from dataclasses import replace
            return replace(cached[1], message_id=m_id)
        try:
            _search = VideosSearch(query, limit=1, with_live=False)
            results = await _search.next()
        except Exception:
            return None
        if results and results["result"]:
            data = results["result"][0]
            track = Track(
                id=data.get("id"),
                channel_name=data.get("channel", {}).get("name"),
                duration=data.get("duration"),
                duration_sec=utils.to_seconds(data.get("duration")),
                message_id=m_id,
                title=data.get("title")[:25],
                thumbnail=data.get("thumbnails", [{}])[-1].get("url").split("?")[0],
                url=data.get("link"),
                view_count=data.get("viewCount", {}).get("short"),
                video=video,
            )
            self.search_cache[cache_key] = (time.monotonic(), track)
            if len(self.search_cache) > 256:
                oldest = min(self.search_cache, key=lambda key: self.search_cache[key][0])
                self.search_cache.pop(oldest, None)
            return track
        return None

    async def playlist(self, limit: int, user: str, url: str, video: bool) -> list[Track | None]:
        tracks = []
        try:
            plist = await Playlist.get(url)
            for data in plist["videos"][:limit]:
                track = Track(
                    id=data.get("id"),
                    channel_name=data.get("channel", {}).get("name", ""),
                    duration=data.get("duration"),
                    duration_sec=utils.to_seconds(data.get("duration")),
                    title=data.get("title")[:25],
                    thumbnail=data.get("thumbnails")[-1].get("url").split("?")[0],
                    url=data.get("link").split("&list=")[0],
                    user=user,
                    view_count="",
                    video=video,
                )
                tracks.append(track)
        except Exception:
            pass
        return tracks

    async def stream(self, video_id: str, video: bool = False) -> str | None:
        """Resolve a short-lived media URL so playback can start without a full download."""
        cache_key = (video_id, video)
        cached = self.stream_cache.get(cache_key)
        if cached and time.monotonic() - cached[0] < 300:
            return cached[1]

        lock = self.stream_locks.setdefault(video_id, asyncio.Lock())
        async with lock:
            cached = self.stream_cache.get(cache_key)
            if cached and time.monotonic() - cached[0] < 300:
                return cached[1]
            try:
                url = self.base + video_id
                cookie = self.get_cookies()
                opts = {
                    "quiet": True,
                    "noplaylist": True,
                    "geo_bypass": True,
                    "no_warnings": True,
                    "nocheckcertificate": True,
                    "cookiefile": cookie,
                    "format": (
                        "bestvideo[height<=?720]+bestaudio/best[height<=?720]"
                        if video
                        else "bestaudio[acodec=opus]/bestaudio"
                    ),
                }

                def _extract():
                    with yt_dlp.YoutubeDL(opts) as ydl:
                        info = ydl.extract_info(url, download=False)
                        return info.get("url") if info else None

                stream_url = await asyncio.wait_for(
                    asyncio.to_thread(_extract),
                    timeout=min(config.DOWNLOAD_TIMEOUT, 45),
                )
                if stream_url:
                    self.stream_cache[cache_key] = (time.monotonic(), stream_url)
                    if len(self.stream_cache) > 128:
                        oldest = min(self.stream_cache, key=lambda key: self.stream_cache[key][0])
                        self.stream_cache.pop(oldest, None)
                    return stream_url
            except Exception as exc:
                logger.warning("Direct stream resolve failed for %s: %s", video_id, exc)
            return None

    async def download(self, video_id: str, video: bool = False) -> str | None:
        lock = self.download_locks.setdefault(video_id, asyncio.Lock())
        async with lock:
            # NTgCalls can pass Opus through directly from WebM/Ogg. AAC/M4A
            # requires decode/resample/re-encode and is more likely to stutter.
            ext = "mp4" if video else "webm"
            filename = Path(f"downloads/{video_id}.{ext}")
            if filename.is_file() and filename.stat().st_size > 0:
                return str(filename)

            for attempt in range(1, config.DOWNLOAD_RETRIES + 1):
                try:
                    if self.api:
                        file_path = await asyncio.wait_for(
                            self.api.download(video_id, video),
                            timeout=config.DOWNLOAD_TIMEOUT,
                        )
                        if file_path and Path(file_path).is_file():
                            return file_path

                    url = self.base + video_id
                    cookie = self.get_cookies()
                    base_opts = {
                        "outtmpl": "downloads/%(id)s.%(ext)s",
                        "quiet": True,
                        "noplaylist": True,
                        "concurrent_fragment_downloads": 8,
                        "retries": 3,
                        "fragment_retries": 3,
                        "socket_timeout": 15,
                        "geo_bypass": True,
                        "no_warnings": True,
                        "overwrites": False,
                        "nocheckcertificate": True,
                        "cookiefile": cookie,
                    }
                    if video:
                        ydl_opts = {
                            **base_opts,
                            "format": "(bestvideo[height<=?720][width<=?1280][ext=mp4])+(bestaudio)",
                            "merge_output_format": "mp4",
                        }
                    else:
                        ydl_opts = {
                            **base_opts,
                            # Opus in WebM is passed through by NTgCalls,
                            # avoiding a real-time AAC decode/re-encode step.
                            "format": (
                                "bestaudio[ext=webm][acodec=opus]/"
                                "bestaudio[acodec=opus]/bestaudio"
                            ),
                        }

                    def _download():
                        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                            ydl.download([url])

                    await asyncio.wait_for(
                        asyncio.to_thread(_download),
                        timeout=config.DOWNLOAD_TIMEOUT,
                    )
                    if filename.is_file() and filename.stat().st_size > 0:
                        return str(filename)
                except asyncio.TimeoutError:
                    logger.warning("Download timed out for %s (attempt %s)", video_id, attempt)
                except (yt_dlp.utils.DownloadError, yt_dlp.utils.ExtractorError) as exc:
                    logger.warning("Download failed for %s (attempt %s): %s", video_id, attempt, exc)
                except Exception as exc:
                    logger.warning("Download failed for %s (attempt %s): %s", video_id, attempt, exc)
                if attempt < config.DOWNLOAD_RETRIES:
                    await asyncio.sleep(min(2 ** attempt, 8))
            return None

    async def progressive(self, video_id: str) -> str | None:
        """Start local FIFO playback while the permanent cache downloads."""
        cached = Path(f"downloads/{video_id}.webm")
        if cached.is_file() and cached.stat().st_size > 0:
            return str(cached)

        stream_url = await self.stream(video_id)
        if not stream_url:
            return None

        fifo = Path("cache") / f"{video_id}.fifo"
        try:
            fifo.unlink(missing_ok=True)
            os.mkfifo(fifo, 0o600)
            process = await asyncio.create_subprocess_exec(
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin",
                "-reconnect", "1", "-reconnect_streamed", "1",
                "-reconnect_delay_max", "5", "-fflags", "+genpts",
                "-i", stream_url, "-vn", "-ac", "2", "-ar", "48000",
                "-c:a", "pcm_s16le", "-f", "wav", str(fifo),
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            self.fifo_processes[str(fifo)] = process
            asyncio.create_task(self.download(video_id))
            return str(fifo)
        except Exception as exc:
            logger.warning("Progressive FIFO failed for %s: %s", video_id, exc)
            fifo.unlink(missing_ok=True)
            return None

    async def cleanup_progressive(self, path: str | None) -> None:
        if not path or not path.endswith(".fifo"):
            return
        process = self.fifo_processes.pop(path, None)
        if process and process.returncode is None:
            process.terminate()
            try:
                await asyncio.wait_for(process.wait(), timeout=2)
            except asyncio.TimeoutError:
                process.kill()
        Path(path).unlink(missing_ok=True)
