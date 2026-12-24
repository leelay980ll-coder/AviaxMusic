# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


import io
import os
import platform
import shutil
import stat
import zipfile
from pathlib import Path
from urllib.request import Request, urlopen

from anony import logger


TOOLS_DIR = Path(".tools").resolve()
DENO_URL = (
    "https://github.com/denoland/deno/releases/latest/download/"
    "deno-{arch}-unknown-linux-gnu.zip"
)


def _prepend_path(path: Path) -> None:
    current = os.environ.get("PATH", "")
    parts = current.split(os.pathsep) if current else []
    if str(path) not in parts:
        os.environ["PATH"] = os.pathsep.join([str(path), *parts])


def _configure_ffmpeg() -> bool:
    """Make an FFmpeg executable available to subprocess-based players."""
    if shutil.which("ffmpeg"):
        return True

    try:
        import imageio_ffmpeg

        ffmpeg_path = Path(imageio_ffmpeg.get_ffmpeg_exe())
        if ffmpeg_path.exists():
            _prepend_path(ffmpeg_path.parent)
            logger.info(f"Using bundled FFmpeg: {ffmpeg_path}")
            return True
    except Exception as exc:
        logger.warning(f"Bundled FFmpeg is unavailable: {exc}")

    return False


def _deno_arch() -> str:
    machine = platform.machine().lower()
    if machine in ("x86_64", "amd64"):
        return "x86_64"
    if machine in ("aarch64", "arm64"):
        return "aarch64"
    return ""


def _install_deno() -> bool:
    """Download a static Deno binary into .tools/ (no root or apt needed)."""
    try:
        arch = _deno_arch()
        if not arch:
            logger.warning(f"Unsupported CPU architecture for Deno: {platform.machine()}")
            return False

        TOOLS_DIR.mkdir(parents=True, exist_ok=True)
        url = DENO_URL.format(arch=arch)
        logger.info(f"Downloading Deno from {url} ...")
        req = Request(url, headers={"User-Agent": "aviaxmusic-setup"})
        with urlopen(req, timeout=120) as resp:
            data = resp.read()

        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            zf.extractall(TOOLS_DIR)

        deno = TOOLS_DIR / "deno"
        deno.chmod(deno.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        _prepend_path(TOOLS_DIR)
        logger.info(f"Deno installed: {deno}")
        return True
    except Exception as exc:
        logger.warning(f"Deno install failed: {exc}")
        return False


def _configure_deno() -> bool:
    if shutil.which("deno"):
        return True
    if (TOOLS_DIR / "deno").exists():
        _prepend_path(TOOLS_DIR)
        return True
    return _install_deno()


def ensure_dirs():
    """
    Ensure that the necessary directories and media tools exist.
    """
    if not _configure_ffmpeg():
        logger.warning("FFmpeg is unavailable; audio/video playback may not work until it is installed.")
    if not _configure_deno():
        logger.warning("Deno is unavailable; yt-dlp JavaScript challenges may be limited.")

    for dir in ["cache", "downloads"]:
        Path(dir).mkdir(parents=True, exist_ok=True)
    logger.info("Cache directories updated.")
