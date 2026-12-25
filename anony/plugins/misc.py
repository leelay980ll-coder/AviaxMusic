# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


import time
import asyncio

from pyrogram import enums, errors, filters, types

from anony import anon, app, config, db, lang, queue, tasks, userbot, yt
from anony.helpers import buttons


@app.on_message(filters.video_chat_started, group=19)
@app.on_message(filters.video_chat_ended, group=20)
async def _watcher_vc(_, m: types.Message):
    await anon.stop(m.chat.id)


async def auto_leave():
    while True:
        await asyncio.sleep(3600)
        for ub in userbot.clients:
            try:
                chats = [dialog.chat.id async for dialog in ub.get_dialogs()
                            if dialog.chat.type in [
                                enums.ChatType.GROUP, enums.ChatType.SUPERGROUP,
                            ]][-20:]
                for chat in chats:
                    if chat in [app.logger, -1001686672798, -1001549206010]:
                        continue
                    if chat in db.active_calls:
                        continue
                    await ub.leave_chat(chat)
                    await asyncio.sleep(7)
            except asyncio.CancelledError:
                raise
            except Exception:
                continue


def _sync_media_time(media, is_playing: bool) -> int:
    """Current position (seconds) derived from timestamps, no 1s tick loop.

    While playing, position = media.time + elapsed since started_at.
    While paused, started_at is None and media.time is frozen.
    """
    if media is None:
        return 0
    if is_playing and media.started_at is not None:
        elapsed = int(time.monotonic() - media.started_at)
        pos = media.time + max(0, elapsed)
        if media.duration_sec:
            pos = min(pos, media.duration_sec)
        return pos
    return media.time


async def update_timer(length=10):
    while True:
        await asyncio.sleep(config.TIMER_UPDATE_INTERVAL)
        for chat_id in list(db.active_calls):
            is_playing = await db.playing(chat_id)
            media = queue.get_current(chat_id)
            if not media:
                continue
            # Keep media.time fresh for seek/9D/vc_watcher readers.
            media.time = _sync_media_time(media, is_playing)
            if not is_playing:
                continue
            try:
                duration, message_id = media.duration_sec, media.message_id
                if not duration or not message_id or not media.time:
                    continue
                played = media.time
                remaining = duration - played
                pos = min(int((played / duration) * length), length - 1)
                timer = "—" * pos + "◉" + "—" * (length - pos - 1)

                if remaining <= 30:
                    next = queue.get_next(chat_id, check=True)
                    if isinstance(getattr(next, 'thumbnail', None), str):
                        yt.cache_later(next.id, next.video, delay=0)

                if remaining < 10:
                    remove = True
                else:
                    timer = f"{time.strftime('%M:%S', time.gmtime(played))} | {timer} | -{time.strftime('%M:%S', time.gmtime(remaining))}"
                    remove = False

                if not timer and not remove:
                    continue

                await app.edit_message_reply_markup(
                    chat_id=chat_id,
                    message_id=message_id,
                    reply_markup=buttons.controls(
                        chat_id=chat_id, timer=timer, remove=remove
                    ),
                )
            except asyncio.CancelledError:
                raise
            except Exception:
                pass


async def vc_watcher(sleep=15):
    while True:
        await asyncio.sleep(sleep)
        for chat_id in list(db.active_calls):
            try:
                client = await db.get_assistant(chat_id)
                media = queue.get_current(chat_id)
                if media:
                    media.time = _sync_media_time(media, await db.playing(chat_id))
                participants = await client.get_participants(chat_id)
                if len(participants) < 2 and media.time > 30:
                    _lang = await lang.get_lang(chat_id)
                    try:
                        sent = await app.edit_message_reply_markup(
                            chat_id=chat_id,
                            message_id=media.message_id,
                            reply_markup=buttons.controls(
                                chat_id=chat_id, status=_lang["stopped"], remove=True
                            ),
                        )
                        await anon.stop(chat_id)
                        await sent.reply_text(_lang["auto_left"])
                    except errors.MessageIdInvalid:
                        pass
            except asyncio.CancelledError:
                raise
            except Exception:
                continue


if config.AUTO_END:
    tasks.append(asyncio.create_task(vc_watcher()))
if config.AUTO_LEAVE:
    tasks.append(asyncio.create_task(auto_leave()))
tasks.append(asyncio.create_task(update_timer()))
