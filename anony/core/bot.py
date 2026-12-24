# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


import pyrogram
import inspect

from anony import config, logger
from anony.core import rich_ui


class Bot(pyrogram.Client):
    def __init__(self):
        super().__init__(
            name="Anony",
            api_id=config.API_ID,
            api_hash=config.API_HASH,
            bot_token=config.BOT_TOKEN,
            parse_mode=pyrogram.enums.ParseMode.HTML,
            max_concurrent_transmissions=7,
            link_preview_options=pyrogram.types.LinkPreviewOptions(is_disabled=True),
        )
        self.owner = config.OWNER_ID
        self.logger = config.LOGGER_ID
        self.bl_users = pyrogram.filters.user()
        self.sudoers = pyrogram.filters.user(self.owner)

    async def send_message(self, chat_id, text, *args, **kwargs):
        """Send all HTML text through Telegram Rich Messages in private and group chats."""
        if isinstance(text, str):
            markup = kwargs.get("reply_markup")
            parse_mode = kwargs.get("parse_mode")
            mode = str(getattr(parse_mode, "value", parse_mode) or "HTML").upper()
            if mode != "HTML" or args or kwargs.get("entities"):
                raise ValueError("Rich Message requires HTML text without positional extras or entities")
            rich = rich_ui.rich_input(text, markup)
            if rich is None:
                raise ValueError("This keyboard contains a button type not supported by the Rich Message renderer")
            options = self._rich_send_options(kwargs)
            reply_to = kwargs.get("reply_to_message_id")
            if reply_to and "reply_parameters" not in options:
                options["reply_parameters"] = pyrogram.types.ReplyParameters(message_id=reply_to)
            if markup is not None and not isinstance(markup, pyrogram.types.InlineKeyboardMarkup):
                options["reply_markup"] = markup
            return await self.send_rich_message(chat_id, rich, **options)
        return await super().send_message(chat_id, text, *args, **kwargs)

    async def edit_message_text(self, chat_id, message_id, text=None, *args, **kwargs):
        """Edit all HTML text through Telegram Rich Messages."""
        if isinstance(text, str):
            markup = kwargs.get("reply_markup")
            parse_mode = kwargs.get("parse_mode")
            mode = str(getattr(parse_mode, "value", parse_mode) or "HTML").upper()
            if mode != "HTML" or args or kwargs.get("entities"):
                raise ValueError("Rich Message edit requires HTML text without positional extras or entities")
            rich = rich_ui.rich_input(text, markup)
            if rich is None:
                raise ValueError("This keyboard contains a button type not supported by the Rich Message renderer")
            options = {}
            if "business_connection_id" in kwargs:
                options["business_connection_id"] = kwargs["business_connection_id"]
            return await super().edit_message_text(
                chat_id, message_id, text=None, rich_message=rich, **options
            )
        return await super().edit_message_text(chat_id, message_id, text, *args, **kwargs)

    @staticmethod
    def _rich_send_options(values):
        keys = (
            "disable_notification", "message_thread_id", "direct_messages_topic_id",
            "ephemeral_message_parameters", "effect_id", "reply_parameters",
            "protect_content", "business_connection_id", "allow_paid_broadcast",
            "suggested_post_parameters",
        )
        return {key: values[key] for key in keys if key in values and values[key] is not None}

    async def _send_rich_media(self, method, media_arg, media_tag, media_type, *args, **kwargs):
        """Send media and its caption/buttons in a single native Rich Message."""
        sender = getattr(super(), method)
        values = inspect.signature(sender).bind_partial(*args, **kwargs).arguments
        chat_id = values["chat_id"]
        media = values[media_arg]
        markup = values.get("reply_markup")
        caption = values.get("caption") or ""
        if not isinstance(caption, str):
            raise TypeError("Rich Message media captions must be strings")

        media_options = {}
        accepted = inspect.signature(media_type).parameters
        for key in accepted:
            if key not in {"media", "caption", "parse_mode", "caption_entities"} and values.get(key) is not None:
                media_options[key] = values[key]
        rich_media = media_type(media, caption="", **media_options)
        rich_body = rich_ui.rich_html(caption, markup)
        if rich_body is None:
            raise ValueError("This keyboard contains a button type not supported by the Rich Message renderer")
        content = f'<{media_tag} src="tg://{media_arg}?id=aviax_media"'
        if media_tag == "img":
            content += "/>"
        else:
            content += ">"
            content += f"</{media_tag}>"
        if rich_body:
            content += "<br/>" + rich_body
        rich = pyrogram.types.InputRichMessage(
            html=content,
            media=[pyrogram.types.InputRichMessageMedia(id="aviax_media", media=rich_media)],
        )
        options = self._rich_send_options(values)
        reply_to = values.get("reply_to_message_id")
        if reply_to and "reply_parameters" not in options:
            reply_options = {"message_id": reply_to}
            reply_chat = values.get("reply_to_chat_id")
            if reply_chat is not None:
                reply_options["chat_id"] = reply_chat
            options["reply_parameters"] = pyrogram.types.ReplyParameters(**reply_options)
        if markup is not None and not isinstance(markup, pyrogram.types.InlineKeyboardMarkup):
            options["reply_markup"] = markup
        try:
            return await self.send_rich_message(chat_id, rich, **options)
        except Exception as ex:
            logger.error(f"Rich media send failed for {method}: {ex}")
            raise

    async def send_photo(self, chat_id, photo, *args, **kwargs):
        return await self._send_rich_media(
            "send_photo", "photo", "img", pyrogram.types.InputMediaPhoto,
            chat_id, photo, *args, **kwargs,
        )

    async def edit_message_reply_markup(self, chat_id, message_id, *args, **kwargs):
        markup = kwargs.get("reply_markup", args[0] if args else None)
        message = await self.get_messages(chat_id, message_id)
        rich = self._rich_message_from_existing(message, markup)
        return await super().edit_message_text(chat_id, message_id, text=None, rich_message=rich)

    async def _send_caption_media(self, method, media_arg, media_tag, media_type, *args, **kwargs):
        return await self._send_rich_media(
            method, media_arg, media_tag, media_type, *args, **kwargs
        )

    async def send_audio(self, *args, **kwargs):
        return await self._send_caption_media("send_audio", "audio", "audio", pyrogram.types.InputMediaAudio, *args, **kwargs)

    async def send_video(self, *args, **kwargs):
        return await self._send_caption_media("send_video", "video", "video", pyrogram.types.InputMediaVideo, *args, **kwargs)

    async def send_animation(self, *args, **kwargs):
        return await self._send_caption_media("send_animation", "animation", "video", pyrogram.types.InputMediaAnimation, *args, **kwargs)

    async def send_document(self, *args, **kwargs):
        return await self._send_caption_media("send_document", "document", "tg-document", pyrogram.types.InputMediaDocument, *args, **kwargs)

    async def send_voice(self, *args, **kwargs):
        return await self._send_caption_media("send_voice", "voice", "audio", pyrogram.types.InputMediaVoiceNote, *args, **kwargs)

    async def edit_message_caption(self, *args, **kwargs):
        values = inspect.signature(super().edit_message_caption).bind_partial(*args, **kwargs).arguments
        chat_id = values["chat_id"]
        message_id = values["message_id"]
        caption = values.get("caption") or ""
        markup = values.get("reply_markup")
        message = await self.get_messages(chat_id, message_id)
        rich = self._rich_message_from_existing(message, markup, caption=caption)
        options = {}
        if values.get("business_connection_id") is not None:
            options["business_connection_id"] = values["business_connection_id"]
        if values.get("show_caption_above_media") is not None:
            options["show_caption_above_media"] = values["show_caption_above_media"]
        return await super().edit_message_text(
            chat_id, message_id, text=None, rich_message=rich, **options
        )

    @staticmethod
    def _rich_message_from_existing(message, markup=None, caption=None):
        """Rebuild an existing text/media message with native Rich HTML and buttons."""
        if message is None:
            raise ValueError("Cannot convert a missing message to a Rich Message")
        if caption is None:
            text = getattr(message, "caption", None) or getattr(message, "text", None) or ""
        else:
            text = caption
        rich_body = rich_ui.rich_html(text, markup)
        if rich_body is None:
            raise ValueError("This keyboard contains a button type not supported by the Rich Message renderer")
        media_map = (
            ("photo", "photo", "img", pyrogram.types.InputMediaPhoto),
            ("animation", "animation", "video", pyrogram.types.InputMediaAnimation),
            ("video", "video", "video", pyrogram.types.InputMediaVideo),
            ("audio", "audio", "audio", pyrogram.types.InputMediaAudio),
            ("document", "document", "tg-document", pyrogram.types.InputMediaDocument),
            ("voice", "voice", "audio", pyrogram.types.InputMediaVoiceNote),
        )
        for attribute, media_id, tag, input_type in media_map:
            obj = getattr(message, attribute, None)
            file_id = getattr(obj, "file_id", None) if obj else None
            if not file_id:
                continue
            media_key = "edited_media"
            source = f'<{tag} src="tg://{media_id}?id={media_key}"'
            source += "/>" if tag == "img" else f"></{tag}>"
            rich = pyrogram.types.InputRichMessage(
                html=source + ("<br/>" + rich_body if rich_body else ""),
                media=[pyrogram.types.InputRichMessageMedia(id=media_key, media=input_type(file_id))],
            )
            return rich
        return rich_ui.rich_input(text, markup)

    async def boot(self):
        """
        Starts the bot and performs initial setup.

        Raises:
            SystemExit: If the bot fails to access the log group or is not an administrator in the logger group.
        """
        await super().start()
        self.id = self.me.id
        self.name = config.BOT_NAME or self.me.first_name
        self.username = self.me.username
        self.mention = self.me.mention

        try:
            await self.send_message(
                self.logger,
                f"<b>{config.BOT_NAME}</b>\n\n✅ Bot started successfully.",
            )
            get = await self.get_chat_member(self.logger, self.id)
        except Exception as ex:
            raise SystemExit(f"Bot has failed to access the log group: {self.logger}\nReason: {ex}")

        if get.status != pyrogram.enums.ChatMemberStatus.ADMINISTRATOR:
            raise SystemExit("Please promote the bot as an admin in logger group.")
        logger.info(f"Bot started as @{self.username}")

    async def exit(self):
        """
        Asynchronously stops the bot.
        """
        await super().stop()
        logger.info("Bot stopped.")
