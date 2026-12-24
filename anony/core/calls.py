# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


import asyncio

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
        self.prefetch_tasks: dict[int, asyncio.Task] = {}

    async def _prefetch_next(self, chat_id: int) -> None:
        next_media = queue.get_next(chat_id, check=True)
        if not isinstance(next_media, Track) or next_media.file_path:
            return
        try:
            next_media.file_path = await yt.stream(
                next_media.id,
                video=next_media.video,
            )
            if not next_media.file_path:
                next_media.file_path = await yt.download(
                    next_media.id,
                    video=next_media.video,
                )
        except Exception as exc:
            logger.warning("Prefetch failed for %s: %s", next_media.id, exc)

    def _schedule_prefetch(self, chat_id: int) -> None:
        task = self.prefetch_tasks.get(chat_id)
        if task and not task.done():
            return
        self.prefetch_tasks[chat_id] = asyncio.create_task(
            self._prefetch_next(chat_id)
        )

    async def pause(self, chat_id: int) -> bool:
        client = await db.get_assistant(chat_id)
        await db.playing(chat_id, paused=True)
        return await client.pause(chat_id)

    async def resume(self, chat_id: int) -> bool:
        client = await db.get_assistant(chat_id)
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
        # Start the voice stream first. Generating a thumbnail can involve a
        # network request and must not delay the first audible frame.
        _thumb = config.DEFAULT_THUMB if config.THUMB_GEN and not isinstance(media, Track) else None

        if not media.file_path:
            await message.edit_text(_lang["error_no_file"].format(config.SUPPORT_CHAT))
            return await self.play_next(chat_id)

        is_remote_stream = isinstance(media.file_path, str) and media.file_path.startswith(("http://", "https://"))
        ffmpeg_parameters = None
        # Direct YouTube URLs are latency-sensitive and can make ntgcalls
        # tear down the transport when an FFmpeg filter is attached. Keep
        # remote playback raw; apply 9D only after a local fallback download.
        if (
            not is_remote_stream
            and config.AUDIO_PROFILE not in {"off", "none", "flat"}
            and config.AUDIO_FILTER
        ):
            ffmpeg_parameters = f"-af {config.AUDIO_FILTER}"
        if seek_time > 1:
            ffmpeg_parameters = f"-ss {seek_time} {ffmpeg_parameters or ''}".strip()

        stream = types.MediaStream(
            media_path=media.file_path,
            audio_parameters=types.AudioQuality.HIGH,
            video_parameters=types.VideoQuality.HD_720p,
            audio_flags=types.MediaStream.Flags.REQUIRED,
            video_flags=(
                types.MediaStream.Flags.AUTO_DETECT
                if media.video
                else types.MediaStream.Flags.IGNORE
            ),
            ffmpeg_parameters=ffmpeg_parameters,
        )
        try:
            try:
                await client.play(
                    chat_id=chat_id,
                    stream=stream,
                    config=types.GroupCallConfig(auto_start=False),
                )
            except Exception:
                if not ffmpeg_parameters or not config.AUDIO_FILTER:
                    raise
                # Never let an optional 9D filter prevent playback. Retry the
                # same source raw so the assistant stays in the voice chat.
                logger.warning("Audio filter failed for %s; retrying raw stream", media.id)
                stream.ffmpeg_parameters = f"-ss {seek_time}" if seek_time > 1 else None
                await client.play(
                    chat_id=chat_id,
                    stream=stream,
                    config=types.GroupCallConfig(auto_start=False),
                )
            if not seek_time:
                media.time = 1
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
            if isinstance(media.file_path, str) and media.file_path.startswith(("http://", "https://")):
                logger.warning("Direct stream rejected for %s; falling back to local download", media.id)
                media.file_path = await yt.download(media.id, video=media.video)
                if media.file_path:
                    return await self.play_media(chat_id, message, media, seek_time)
            await message.edit_text(_lang["error_no_audio"])
            await self.play_next(chat_id)
        except (ConnectionError, ConnectionNotFound, TelegramServerError):
            await self.stop(chat_id)
            await message.edit_text(_lang["error_tg_server"])
        except RTMPStreamingUnsupported:
            await self.stop(chat_id)
            await message.edit_text(_lang["error_rtmp"])


    async def replay(self, chat_id: int) -> None:
        if not await db.get_call(chat_id):
            return

        media = queue.get_current(chat_id)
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
            media.file_path = await yt.stream(media.id, video=media.video)
            if not media.file_path:
                media.file_path = await yt.download(media.id, video=media.video)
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
            client = PyTgCalls(ub, cache_duration=100)
            await client.start()
            self.clients.append(client)
            await self.decorators(client)
        logger.info("PyTgCalls client(s) started.")
