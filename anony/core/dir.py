# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


import io
import os
import platform
import shutil
import stat
import subprocess
import tarfile
import time
import socket
import zipfile
from pathlib import Path
from urllib.request import Request, urlopen

from anony import logger


TOOLS_DIR = Path(".tools").resolve()
DENO_URL = (
    "https://github.com/denoland/deno/releases/latest/download/"
    "deno-{arch}-unknown-linux-gnu.zip"
)
# Static FFmpeg builds (no root, no apt). Downloaded once on first run.
FFMPEG_URL = (
    "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/"
    "ffmpeg-master-latest-{arch}-gpl.tar.xz"
)
# Bundled MongoDB, used only when the configured MONGO_URL cannot be reached.
MONGO_URL_TPL = "https://fastdl.mongodb.org/linux/mongodb-linux-x86_64-debian12-7.0.14.tgz"
MONGO_DATA_DIR = Path(".mongo-data").resolve()
LOCAL_MONGO_URL = "mongodb://127.0.0.1:27017"
_mongo_proc = None


def _prepend_path(path: Path) -> None:
    current = os.environ.get("PATH", "")
    parts = current.split(os.pathsep) if current else []
    if str(path) not in parts:
        os.environ["PATH"] = os.pathsep.join([str(path), *parts])


def _deno_arch() -> str:
    machine = platform.machine().lower()
    if machine in ("x86_64", "amd64"):
        return "x86_64"
    if machine in ("aarch64", "arm64"):
        return "aarch64"
    return ""


def _ffmpeg_arch() -> str:
    machine = platform.machine().lower()
    if machine in ("x86_64", "amd64"):
        return "linux64"
    if machine in ("aarch64", "arm64"):
        return "linuxarm64"
    return ""


def _install_ffmpeg() -> bool:
    """Download a static FFmpeg build into .tools/ (no root or apt needed)."""
    try:
        arch = _ffmpeg_arch()
        if not arch:
            logger.warning(f"Unsupported CPU architecture for FFmpeg: {platform.machine()}")
            return False

        TOOLS_DIR.mkdir(parents=True, exist_ok=True)
        url = FFMPEG_URL.format(arch=arch)
        logger.info(f"Downloading FFmpeg from {url} ...")
        req = Request(url, headers={"User-Agent": "aviaxmusic-setup"})
        with urlopen(req, timeout=300) as resp:
            data = resp.read()

        with tarfile.open(fileobj=io.BytesIO(data), mode="r:xz") as tf:
            for member in tf.getmembers():
                name = Path(member.name).name
                if member.isfile() and name in ("ffmpeg", "ffprobe"):
                    src = tf.extractfile(member)
                    target = TOOLS_DIR / name
                    with open(target, "wb") as fh:
                        shutil.copyfileobj(src, fh)
                    target.chmod(
                        target.stat().st_mode
                        | stat.S_IXUSR
                        | stat.S_IXGRP
                        | stat.S_IXOTH
                    )

        ffmpeg = TOOLS_DIR / "ffmpeg"
        if not ffmpeg.exists():
            logger.warning("FFmpeg archive did not contain a binary")
            return False
        _prepend_path(TOOLS_DIR)
        logger.info(f"FFmpeg installed: {ffmpeg}")
        return True
    except Exception as exc:
        logger.warning(f"FFmpeg install failed: {exc}")
        return False


def _configure_ffmpeg() -> bool:
    """Make an FFmpeg executable available to subprocess-based players."""
    if shutil.which("ffmpeg"):
        return True
    if (TOOLS_DIR / "ffmpeg").exists():
        _prepend_path(TOOLS_DIR)
        return True

    try:
        import imageio_ffmpeg

        ffmpeg_path = Path(imageio_ffmpeg.get_ffmpeg_exe())
        if ffmpeg_path.exists():
            _prepend_path(ffmpeg_path.parent)
            logger.info(f"Using bundled FFmpeg: {ffmpeg_path}")
            return True
    except Exception:
        pass

    return _install_ffmpeg()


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


def _port_open(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=2):
            return True
    except OSError:
        return False


def _install_mongod() -> Path | None:
    mongod = TOOLS_DIR / "mongodb" / "bin" / "mongod"
    if mongod.exists():
        return mongod

    logger.info(f"Downloading MongoDB from {MONGO_URL_TPL} ...")
    req = Request(MONGO_URL_TPL, headers={"User-Agent": "aviaxmusic-setup"})
    with urlopen(req, timeout=300) as resp:
        data = resp.read()

    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tf:
        for member in tf.getmembers():
            if member.isfile() and member.name.endswith("/bin/mongod"):
                src = tf.extractfile(member)
                mongod.parent.mkdir(parents=True, exist_ok=True)
                with open(mongod, "wb") as fh:
                    shutil.copyfileobj(src, fh)
                mongod.chmod(mongod.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
                return mongod
    return None


def start_local_mongo() -> bool:
    """Download (once) and start a private MongoDB on 127.0.0.1:27017."""
    global _mongo_proc
    if _port_open("127.0.0.1", 27017):
        return True
    try:
        mongod = _install_mongod()
        if not mongod:
            logger.warning("MongoDB archive did not contain a mongod binary")
            return False
        MONGO_DATA_DIR.mkdir(parents=True, exist_ok=True)
        log_file = open(TOOLS_DIR / "mongod.log", "ab")
        _mongo_proc = subprocess.Popen(
            [
                str(mongod),
                "--dbpath", str(MONGO_DATA_DIR),
                "--bind_ip", "127.0.0.1",
                "--port", "27017",
                "--wiredTigerCacheSizeGB", "0.25",
            ],
            stdout=log_file,
            stderr=subprocess.STDOUT,
        )
        for _ in range(90):
            if _port_open("127.0.0.1", 27017):
                logger.info("Local MongoDB is ready on 127.0.0.1:27017")
                return True
            if _mongo_proc.poll() is not None:
                break
            time.sleep(1)
        logger.warning("Local MongoDB did not start; see .tools/mongod.log")
        return False
    except Exception as exc:
        logger.warning(f"Local MongoDB start failed: {exc}")
        return False
