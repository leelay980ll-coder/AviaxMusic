# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


import time
from pathlib import Path

import psutil

from pyrogram import filters, types
from anony import app, anon, boot, config, lang, logger
from anony.helpers import buttons


@app.on_message(filters.command(["alive", "ping"]) & ~app.bl_users)
@lang.language()
async def _ping(_, m: types.Message):
    start = time.time()
    sent = await m.reply_text(m.lang["pinging"])
    get_time = lambda s: (lambda r: (f"{r[-1]}, " if r[-1][:-4] != "0" else "") + ":".join(reversed(r[:-1])))([f"{v}{u}" for v, u in zip([s%60, (s//60)%60, (s//3600)%24, s//86400], ["s", "m", "h", "days"])])
    uptime = get_time(int(time.time() - boot))
    latency = round((time.time() - start) * 1000, 2)
    caption = m.lang["ping_pong"].format(
        latency,
        uptime,
        psutil.cpu_percent(interval=0),
        psutil.virtual_memory().percent,
        psutil.disk_usage("/").percent,
        await anon.ping(),
    )
    markup = buttons.ping_markup(m.lang["support"])

    image = config.PING_IMG
    if image and not str(image).startswith(("http://", "https://")):
        # Telegram photo file IDs are valid photo inputs and must not be
        # mistaken for local filesystem paths.
        image_text = str(image)
        looks_like_path = "/" in image_text or "\\" in image_text or image_text.startswith((".", "~"))
        if looks_like_path:
            image_path = Path(image_text).expanduser()
            if not image_path.is_absolute():
                image_path = Path(__file__).resolve().parents[2] / image_path
            image = str(image_path) if image_path.is_file() else None

    try:
        if image:
            await sent.edit_media(
                media=types.InputMediaPhoto(media=image, caption=caption),
                reply_markup=markup,
            )
        else:
            await sent.edit_text(caption, reply_markup=markup)
    except Exception as exc:
        logger.warning("Ping photo response failed: %s", exc)
        try:
            if image:
                await app.send_photo(
                    chat_id=m.chat.id,
                    photo=image,
                    caption=caption,
                    reply_markup=markup,
                )
                await sent.delete()
            else:
                await sent.edit_text(caption, reply_markup=markup)
        except Exception as fallback_exc:
            logger.warning("Ping photo fallback failed: %s", fallback_exc)
            await sent.edit_text(caption, reply_markup=markup)
