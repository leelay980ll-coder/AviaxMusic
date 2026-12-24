# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


import shutil
import os
from pathlib import Path

from anony import logger


def _configure_ffmpeg():
    """Make a bundled FFmpeg executable available to subprocess-based players."""
    if shutil.which("ffmpeg"):
        return True

    try:
        import imageio_ffmpeg

        ffmpeg_path = Path(imageio_ffmpeg.get_ffmpeg_exe())
        if ffmpeg_path.exists():
            os.environ["PATH"] = f"{ffmpeg_path.parent}{os.pathsep}{os.environ.get('PATH', '')}"
            logger.info("Using bundled FFmpeg: %s", ffmpeg_path)
            return True
    except Exception as exc:
        logger.warning("Bundled FFmpeg is unavailable: %s", exc)

    return False


def ensure_dirs():
    """
    Ensure that the necessary directories exist.
    """
    if not _configure_ffmpeg():
        logger.warning("FFmpeg is unavailable; audio/video playback may not work until it is installed.")
    if not shutil.which("deno"):
        logger.warning("Deno is unavailable; yt-dlp JavaScript challenges may be limited.")

    for dir in ["cache", "downloads"]:
        Path(dir).mkdir(parents=True, exist_ok=True)
    logger.info("Cache directories updated.")
