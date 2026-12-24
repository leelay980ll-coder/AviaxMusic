# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic

"""Tiny HTTP endpoint so platform health checks (Altare, Heroku, etc.)
see the worker as alive while the Telegram bot runs."""

import asyncio
import os
import time

from aiohttp import web

from anony import logger


BOOT = time.time()


def _port() -> int:
    for key in ("PORT", "APP_PORT", "SERVER_PORT"):
        value = os.getenv(key)
        if value and value.isdigit():
            return int(value)
    return 36781


async def _index(request: web.Request) -> web.Response:
    uptime = int(time.time() - BOOT)
    return web.json_response({"status": "ok", "service": "aviaxmusic", "uptime": uptime})


async def _health(request: web.Request) -> web.Response:
    return web.Response(text="ok")


async def start() -> None:
    app = web.Application()
    app.router.add_get("/", _index)
    app.router.add_get("/health", _health)
    app.router.add_get("/healthz", _health)

    runner = web.AppRunner(app, access_log=None)
    try:
        await runner.setup()
        site = web.TCPSite(runner, "0.0.0.0", _port())
        await site.start()
        logger.info(f"Health server listening on 0.0.0.0:{_port()}")
    except Exception as exc:
        logger.warning(f"Health server could not start: {exc}")
        await runner.cleanup()
        return

    while True:
        await asyncio.sleep(3600)
