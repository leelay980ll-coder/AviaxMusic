# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


import os
import re
import sys
import shutil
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
        self.stream_headers: dict[str, dict] = {}
        self.cache_tasks: dict[tuple[str, bool], asyncio.Task] = {}
        # Background prefetch downloads (PREFETCH_CONCURRENCY, default 1)
        # so playback always keeps the CPU.
        self.cache_slot = asyncio.Semaphore(
            getattr(config, "PREFETCH_CONCURRENCY", 1))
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

    def local_path(self, video_id: str, video: bool = False) -> str | None:
        """Return a finished cached file, if there is one."""
        for ext in (("mp4",) if video else ("webm", "m4a", "opus", "mp3")):
            path = Path(f"downloads/{video_id}.{ext}")
            if path.is_file() and path.stat().st_size > 0:
                # Mark as recently used so popular songs are pruned last.
                os.utime(path)
                return str(path)
        return None

    async def stream(self, video_id: str, video: bool = False) -> str | None:
        """Resolve a short-lived media URL so playback can start without a download."""
        key = (video_id, video)
        lock = self.stream_locks.setdefault(video_id, asyncio.Lock())
        async with lock:
            cached = self.stream_cache.get(key)
            if cached and time.monotonic() - cached[0] < 300:
                return cached[1]
            opts = {
                "quiet": True,
                "noplaylist": True,
                "geo_bypass": True,
                "no_warnings": True,
                "nocheckcertificate": True,
                "socket_timeout": 10,
                "cookiefile": self.get_cookies(),
                # Video needs ONE url that carries both picture and sound.
                "format": (
                    f"best[height<=?{config.VIDEO_MAX_HEIGHT}][acodec!=none][vcodec!=none]"
                    if video
                    else "bestaudio[acodec=opus]/bestaudio/best"
                ),
            }

            def _extract():
                with yt_dlp.YoutubeDL(opts) as ydl:
                    return ydl.extract_info(self.base + video_id, download=False)

            try:
                info = await asyncio.wait_for(asyncio.to_thread(_extract), timeout=30)
                url = info.get("url") if info else None
                if not url:
                    return None
                if len(self.stream_cache) >= 128:
                    self.stream_cache.clear()
                    self.stream_headers.clear()
                self.stream_cache[key] = (time.monotonic(), url)
                self.stream_headers[url] = info.get("http_headers") or {}
                return url
            except Exception as exc:
                logger.warning("Direct stream resolve failed for %s: %s", video_id, exc)
                return None

    async def resolve(self, video_id: str, video: bool = False) -> str | None:
        """Return only a local source; remote URLs are rejected by NTgCalls."""
        return (
            self.local_path(video_id, video)
            or await self.download(video_id, video)
        )

    def cache_later(self, video_id: str, video: bool = False, delay: int = 8) -> None:
        """Download in the background, after playback has started."""
        key = (video_id, video)
        task = self.cache_tasks.get(key)
        if self.local_path(video_id, video) or (task and not task.done()):
            return

        async def _run():
            await asyncio.sleep(delay)
            async with self.cache_slot:
                await self.download(video_id, video)

        task = asyncio.create_task(_run())
        self.cache_tasks[key] = task
        task.add_done_callback(lambda _: self.cache_tasks.pop(key, None))

    def prune_cache(self) -> None:
        """Delete the oldest downloads so the disk never fills up."""
        limit = float(os.getenv("MAX_CACHE_GB", "4")) * 1024**3
        files = []
        for path in Path("downloads").iterdir():
            try:
                stat = path.stat()
                files.append((stat.st_mtime, stat.st_size, path))
            except OSError:
                pass
        total = sum(f[1] for f in files)
        now = time.time()
        for mtime, size, path in sorted(files):
            if total <= limit:
                break
            # Recent files may still be playing or downloading.
            if now - mtime > 3 * 3600:
                path.unlink(missing_ok=True)
                total -= size

    async def download(self, video_id: str, video: bool = False) -> str | None:
        lock = self.download_locks.setdefault(video_id, asyncio.Lock())
        async with lock:
            if found := self.local_path(video_id, video):
                return found
            self.prune_cache()

            if self.api:
                try:
                    path = await asyncio.wait_for(
                        self.api.download(video_id, video),
                        timeout=config.DOWNLOAD_TIMEOUT,
                    )
                    if path and Path(path).is_file():
                        return path
                except Exception as exc:
                    logger.warning("API download failed for %s: %s", video_id, exc)

            # A separate low-priority process: it cannot block the bot, and it
            # can really be killed on timeout (a thread cannot).
            cmd = ["nice", "-n", "15"] if shutil.which("nice") else []
            cmd += [
                sys.executable, "-m", "yt_dlp", "--quiet", "--no-warnings",
                "--no-playlist", "--geo-bypass", "--no-check-certificates",
                "--retries", "3", "--socket-timeout", "15",
                "--concurrent-fragments", str(config.DOWNLOAD_CONCURRENT_FRAGMENTS),
                "-o", "downloads/%(id)s.%(ext)s",
            ]
            if cookie := self.get_cookies():
                cmd += ["--cookies", cookie]
            if video:
                cmd += ["-f", f"bestvideo[height<=?{config.VIDEO_MAX_HEIGHT}][ext=mp4]+bestaudio/best[height<=?{config.VIDEO_MAX_HEIGHT}]",
                        "--merge-output-format", "mp4"]
            else:
                cmd += ["-f", "bestaudio[acodec=opus]/bestaudio[ext=m4a]/bestaudio"]
            cmd.append(self.base + video_id)

            for attempt in range(1, config.DOWNLOAD_RETRIES + 1):
                process = None
                try:
                    process = await asyncio.create_subprocess_exec(
                        *cmd,
                        stdout=asyncio.subprocess.DEVNULL,
                        stderr=asyncio.subprocess.DEVNULL,
                    )
                    await asyncio.wait_for(process.wait(), config.DOWNLOAD_TIMEOUT)
                    if found := self.local_path(video_id, video):
                        return found
                except Exception as exc:
                    logger.warning("Download error for %s: %r", video_id, exc)
                finally:
                    if process and process.returncode is None:
                        process.kill()
                logger.warning("Download failed for %s (attempt %s)", video_id, attempt)
                if attempt < config.DOWNLOAD_RETRIES:
                    await asyncio.sleep(2 ** attempt)
            return None
