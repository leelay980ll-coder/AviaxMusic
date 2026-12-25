# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


import asyncio
import os
import time

from ntgcalls import (ConnectionNotFound, TelegramServerError,
                      RTMPStreamingUnsupported, ConnectionError)
from pyrogram.errors import (ChatSendMediaForbidden, ChatSendPhotosForbidden,
                             MessageIdInvalid)
from pyrogram.types import InputMediaPhoto, Message
from pytgcalls import PyTgCalls, exceptions, types
from pytgcalls.pytgcalls_session import PyTgCallsSession

from anony import (app, config, db, lang, logger,
                   queue, thumb, userbot, yt)
from anony.helpers import Media, Track, buttons


class TgCall(PyTgCalls):
    def __init__(self):
        self.clients = []
        self.no_9d: set[int] = set()
        self._effect_initialized: set[int] = set()
        self.resolve_tasks: set[asyncio.Task] = set()
        self.prefetch_tasks: dict[int, asyncio.Task] = {}

    def _schedule_prefetch(self, chat_id: int) -> None:
        current = queue.get_current(chat_id)
        if isinstance(current, Track):
            yt.cache_later(current.id, current.video)
        next_media = queue.get_next(chat_id, check=True)
        if isinstance(next_media, Track):
            yt.cache_later(next_media.id, next_media.video, delay=20)

    async def pause(self, chat_id: int) -> bool:
        client = await db.get_assistant(chat_id)
        # Freeze position before pausing (timer loop derives it from timestamps).
        media = queue.get_current(chat_id)
        if media is not None and media.started_at is not None:
            media.time += max(0, int(time.monotonic() - media.started_at))
            if media.duration_sec:
                media.time = min(media.time, media.duration_sec)
            media.started_at = None
        await db.playing(chat_id, paused=True)
        return await client.pause(chat_id)

    async def resume(self, chat_id: int) -> bool:
        client = await db.get_assistant(chat_id)
        media = queue.get_current(chat_id)
        if media is not None:
            media.started_at = time.monotonic()
        await db.playing(chat_id, paused=False)
        return await client.resume(chat_id)

    async def stop(self, chat_id: int) -> None:
        client = await db.get_assistant(chat_id)
        queue.clear(chat_id)
        await db.remove_call(chat_id)
        await db.set_loop(chat_id, 0)

        try:
            await client.leave_call(chat_id, close=False)
        except Exception:
            pass


    async def play_media(
        self,
        chat_id: int,
        message: Message,
        media: Media | Track,
        seek_time: int = 0,
    ) -> None:
        client = await db.get_assistant(chat_id)
        _lang = await lang.get_lang(chat_id)
        # Restore the configured audio mode after restart; /9d off remains per-chat.
        if chat_id not in self._effect_initialized:
            if not config.NINE_D_ENABLED:
                self.no_9d.add(chat_id)
            self._effect_initialized.add(chat_id)
        # Owner-uploaded image (file ID) or local path; no image generation.
        _thumb = config.PLAY_IMG or config.DEFAULT_THUMB

        if not media.file_path:
            await message.edit_text(_lang["error_no_file"].format(config.SUPPORT_CHAT))
            return await self.play_next(chat_id)

        def _build(use_filter: bool = True) -> types.MediaStream:
            path = media.file_path
            remote = path.startswith(("http://", "https://"))
            before = []
            if seek_time > 1:
                before.append(f"-ss {seek_time}")
            if remote:
                before.append("-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5")
            params = " ".join(before)
            # Skip the effect when the server is overloaded.
            busy = os.getloadavg()[0] > (os.cpu_count() or 1) * 0.9
            if (use_filter and config.NINE_D_ENABLED and config.AUDIO_FILTER
                    and not busy and chat_id not in self.no_9d):
                params = f"{params} -af {config.AUDIO_FILTER}".strip()
            return types.MediaStream(
                media_path=path,
                audio_parameters=types.AudioQuality.HIGH,
                # 480p cap by default: 720p decode/encode is a major CPU/RAM
                # sink on small VPS/containers (VIDEO_MAX_HEIGHT to raise).
                video_parameters=(
                    types.VideoQuality.SD_480p
                    if config.VIDEO_MAX_HEIGHT <= 480
                    else types.VideoQuality.HD_720p
                ),
                audio_flags=types.MediaStream.Flags.REQUIRED,
                video_flags=(
                    types.MediaStream.Flags.AUTO_DETECT
                    if media.video
                    else types.MediaStream.Flags.IGNORE
                ),
                headers=yt.stream_headers.get(path) or None,
                ffmpeg_parameters=params or None,
            )

        async def _play(use_filter: bool = True):
            await client.play(
                chat_id=chat_id,
                stream=_build(use_filter),
                config=types.GroupCallConfig(auto_start=False),
            )

        # A saved file is steadier than a URL, and URLs expire.
        if isinstance(media, Track):
            if local := yt.local_path(media.id, media.video):
                media.file_path = local
            elif media.file_path.startswith("http"):
                media.file_path = await yt.download(media.id, video=media.video)

        try:
            try:
                await _play()
            except (exceptions.NoActiveGroupCall, ConnectionError, ConnectionNotFound,
                    TelegramServerError, RTMPStreamingUnsupported):
                raise
            except Exception as exc:
                logger.warning("Playback failed for %s: %r; retrying", media.id, exc)
                if isinstance(media, Track) and media.file_path.startswith("http"):
                    media.file_path = await yt.download(media.id, video=media.video)
                    if not media.file_path:
                        raise FileNotFoundError
                    await _play()
                elif config.NINE_D_ENABLED and config.AUDIO_FILTER:
                    await _play(use_filter=False)
                else:
                    raise
            # Sync playback clock for the timestamp-based timer (no 1s loop).
            # Runs for seek restarts too (seek_time>0), not just fresh plays.
            media.time = seek_time if seek_time else 1
            media.started_at = time.monotonic()
            if not seek_time:
                await db.add_call(chat_id)
                text = _lang["play_media"].format(
                    media.url,
                    media.title,
                    media.duration,
                    media.user,
                )
                keyboard = buttons.controls(chat_id)
                try:
                    if _thumb:
                        await message.edit_media(
                            media=InputMediaPhoto(
                                media=_thumb,
                                caption=app._format_ui_text(text),
                            ),
                            reply_markup=keyboard,
                        )
                    else:
                        await message.edit_text(text, reply_markup=keyboard)
                except (ChatSendMediaForbidden, ChatSendPhotosForbidden, MessageIdInvalid):
                    if _thumb:
                        sent = await app.send_photo(
                            chat_id=chat_id,
                            photo=_thumb,
                            caption=text,
                            reply_markup=keyboard,
                        )
                    else:
                        sent = await app.send_message(
                            chat_id=chat_id,
                            text=text,
                            reply_markup=keyboard,
                        )
                    media.message_id = sent.id
                if config.THUMB_GEN and isinstance(media, Track):
                    async def _upgrade_thumbnail():
                        try:
                            generated = await thumb.generate(media)
                            if generated:
                                await message.edit_media(
                                    media=InputMediaPhoto(
                                        media=generated,
                                        caption=app._format_ui_text(text),
                                    ),
                                    reply_markup=keyboard,
                                )
                        except Exception as exc:
                            logger.debug("Background thumbnail update failed: %s", exc)

                    asyncio.create_task(_upgrade_thumbnail())
                self._schedule_prefetch(chat_id)
        except FileNotFoundError:
            await message.edit_text(_lang["error_no_file"].format(config.SUPPORT_CHAT))
            await self.play_next(chat_id)
        except exceptions.NoActiveGroupCall:
            await self.stop(chat_id)
            await message.edit_text(_lang["error_no_call"])
        except exceptions.NoAudioSourceFound:
            await message.edit_text(_lang["error_no_audio"])
            await self.play_next(chat_id)
        except (ConnectionError, ConnectionNotFound, TelegramServerError):
            await self.stop(chat_id)
            await message.edit_text(_lang["error_tg_server"])
        except RTMPStreamingUnsupported:
            await self.stop(chat_id)
            await message.edit_text(_lang["error_rtmp"])
        except Exception:
            # One broken song must not stall the whole queue.
            logger.exception("Could not play %s", media.id)
            await message.edit_text(_lang["error_no_file"].format(config.SUPPORT_CHAT))
            await self.play_next(chat_id)


    async def replay(self, chat_id: int) -> None:
        if not await db.get_call(chat_id):
            return

        media = queue.get_current(chat_id)
        if not media:
            return await self.stop(chat_id)
        _lang = await lang.get_lang(chat_id)
        msg = await app.send_message(chat_id=chat_id, text=_lang["play_again"])
        media.message_id = msg.id
        await self.play_media(chat_id, msg, media)


    async def play_next(self, chat_id: int) -> None:
        if loop := await db.get_loop(chat_id):
            await db.set_loop(chat_id, loop - 1)
            return await self.replay(chat_id)

        media = queue.get_next(chat_id)
        try:
            if media.message_id:
                await app.delete_messages(
                    chat_id=chat_id,
                    message_ids=media.message_id,
                    revoke=True,
                )
                media.message_id = 0
        except Exception:
            pass

        if not media:
            return await self.stop(chat_id)

        _lang = await lang.get_lang(chat_id)
        msg = await app.send_message(chat_id=chat_id, text=_lang["play_next"])
        if not media.file_path:
            media.file_path = await yt.resolve(media.id, media.video)
            if not media.file_path:
                await self.play_next(chat_id)
                return await msg.edit_text(
                    _lang["error_no_file"].format(config.SUPPORT_CHAT)
                )

        media.message_id = msg.id
        await self.play_media(chat_id, msg, media)


    async def ping(self) -> float:
        pings = [client.ping for client in self.clients]
        return round(sum(pings) / len(pings), 2)


    async def decorators(self, client: PyTgCalls) -> None:
        @client.on_update()
        async def update_handler(_, update: types.Update) -> None:
            if isinstance(update, types.StreamEnded):
                if update.stream_type == types.StreamEnded.Type.AUDIO:
                    await self.play_next(update.chat_id)
            elif isinstance(update, types.ChatUpdate):
                if update.status in [
                    types.ChatUpdate.Status.KICKED,
                    types.ChatUpdate.Status.LEFT_GROUP,
                    types.ChatUpdate.Status.CLOSED_VOICE_CHAT,
                ]:
                    await self.stop(update.chat_id)


    async def boot(self) -> None:
        PyTgCallsSession.notice_displayed = True
        for ub in userbot.clients:
            client = PyTgCalls(ub, cache_duration=config.CALL_CACHE_DURATION)
            await client.start()
            self.clients.append(client)
            await self.decorators(client)
        logger.info("PyTgCalls client(s) started.")
