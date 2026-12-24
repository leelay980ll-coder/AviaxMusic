# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


import pyrogram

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
        """Render every bot text message consistently; prefer native Rich Messages."""
        if isinstance(text, str):
            markup = kwargs.get("reply_markup")
            parse_mode = kwargs.get("parse_mode")
            mode = str(getattr(parse_mode, "value", parse_mode) or "HTML").upper()
            rich = rich_ui.rich_input(text, markup) if mode == "HTML" and not args and not kwargs.get("entities") else None
            if rich is not None and hasattr(self, "send_rich_message"):
                options = {
                    key: kwargs[key]
                    for key in (
                        "disable_notification", "message_thread_id", "direct_messages_topic_id",
                        "ephemeral_message_parameters", "effect_id", "reply_parameters",
                        "protect_content", "business_connection_id", "allow_paid_broadcast",
                        "suggested_post_parameters",
                    )
                    if key in kwargs
                }
                reply_to = kwargs.get("reply_to_message_id")
                if reply_to and "reply_parameters" not in options:
                    options["reply_parameters"] = pyrogram.types.ReplyParameters(message_id=reply_to)
                # Rich buttons are part of the rich message HTML, so don't send a second keyboard.
                if markup is not None and not isinstance(markup, pyrogram.types.InlineKeyboardMarkup):
                    options["reply_markup"] = markup
                try:
                    return await self.send_rich_message(chat_id, rich, **options)
                except Exception as ex:
                    logger.warning(f"Rich Message send failed; using regular message: {ex}")

            kwargs["text"] = rich_ui.font_html(text) if mode == "HTML" else text
            if mode == "HTML":
                kwargs["text"] = rich_ui.quote_html(kwargs["text"])
            if markup is not None:
                kwargs["reply_markup"] = rich_ui.font_markup(markup)
            return await super().send_message(chat_id, *args, **kwargs)
        return await super().send_message(chat_id, text, *args, **kwargs)

    async def edit_message_text(self, chat_id, message_id, text=None, *args, **kwargs):
        """Edit using Rich Message HTML where possible; keep regular edit as fallback."""
        if isinstance(text, str):
            markup = kwargs.get("reply_markup")
            parse_mode = kwargs.get("parse_mode")
            mode = str(getattr(parse_mode, "value", parse_mode) or "HTML").upper()
            rich = rich_ui.rich_input(text, markup) if mode == "HTML" and not args and not kwargs.get("entities") else None
            if rich is not None and hasattr(self, "edit_message_text"):
                options = {}
                if "business_connection_id" in kwargs:
                    options["business_connection_id"] = kwargs["business_connection_id"]
                if markup is not None and not isinstance(markup, pyrogram.types.InlineKeyboardMarkup):
                    options["reply_markup"] = markup
                try:
                    return await super().edit_message_text(
                        chat_id, message_id, text=None, rich_message=rich, **options
                    )
                except Exception as ex:
                    logger.warning(f"Rich Message edit failed; using regular edit: {ex}")

            kwargs["text"] = rich_ui.font_html(text) if mode == "HTML" else text
            if mode == "HTML":
                kwargs["text"] = rich_ui.quote_html(kwargs["text"])
            if markup is not None:
                kwargs["reply_markup"] = rich_ui.font_markup(markup)
            return await super().edit_message_text(chat_id, message_id, *args, **kwargs)
        return await super().edit_message_text(chat_id, message_id, text, *args, **kwargs)

    async def send_photo(self, chat_id, photo, *args, **kwargs):
        """Prefer Rich Message photo blocks so photo keyboards use native rich buttons."""
        caption = kwargs.get("caption")
        positional_caption = caption is None and bool(args) and isinstance(args[0], str)
        if positional_caption:
            caption = args[0]
        markup = kwargs.get("reply_markup")
        if isinstance(caption, str) and (not args or (positional_caption and len(args) == 1)) and not kwargs.get("caption_entities"):
            body = rich_ui.rich_html(caption, markup)
            if body is not None and hasattr(self, "send_rich_message"):
                try:
                    rich = pyrogram.types.InputRichMessage(
                        html=f'<img src="tg://photo?id=aviax_start"/><br/>{body}',
                        media=[pyrogram.types.InputRichMessageMedia(
                            id="aviax_start", media=pyrogram.types.InputMediaPhoto(photo)
                        )],
                    )
                    options = {
                        key: kwargs[key]
                        for key in (
                            "disable_notification", "message_thread_id", "direct_messages_topic_id",
                            "ephemeral_message_parameters", "effect_id", "reply_parameters",
                            "protect_content", "business_connection_id", "allow_paid_broadcast",
                            "suggested_post_parameters",
                        )
                        if key in kwargs
                    }
                    reply_to = kwargs.get("reply_to_message_id")
                    if reply_to and "reply_parameters" not in options:
                        options["reply_parameters"] = pyrogram.types.ReplyParameters(message_id=reply_to)
                    if markup is not None and not isinstance(markup, pyrogram.types.InlineKeyboardMarkup):
                        options["reply_markup"] = markup
                    return await self.send_rich_message(chat_id, rich, **options)
                except Exception as ex:
                    logger.warning(f"Rich photo send failed; using regular photo: {ex}")
        if isinstance(caption, str):
            styled_caption = rich_ui.quote_html(rich_ui.font_html(caption))
            if positional_caption:
                args = (styled_caption, *args[1:])
            else:
                kwargs["caption"] = styled_caption
        if markup is not None:
            kwargs["reply_markup"] = rich_ui.font_markup(markup)
        return await super().send_photo(chat_id, photo, *args, **kwargs)

    async def edit_message_reply_markup(self, chat_id, message_id, *args, **kwargs):
        markup = kwargs.get("reply_markup")
        if markup is not None:
            kwargs["reply_markup"] = rich_ui.font_markup(markup)
        return await super().edit_message_reply_markup(chat_id, message_id, *args, **kwargs)

    async def _send_caption_media(self, method, *args, **kwargs):
        """Common caption styling for audio/video/animation/document/voice sends."""
        positional = list(args)
        if len(positional) > 2 and isinstance(positional[2], str):
            positional[2] = rich_ui.quote_html(rich_ui.font_html(positional[2]))
        elif isinstance(kwargs.get("caption"), str):
            kwargs["caption"] = rich_ui.quote_html(rich_ui.font_html(kwargs["caption"]))
        markup = kwargs.get("reply_markup")
        if markup is not None:
            kwargs["reply_markup"] = rich_ui.font_markup(markup)
        return await getattr(super(), method)(*positional, **kwargs)

    async def send_audio(self, *args, **kwargs):
        return await self._send_caption_media("send_audio", *args, **kwargs)

    async def send_video(self, *args, **kwargs):
        return await self._send_caption_media("send_video", *args, **kwargs)

    async def send_animation(self, *args, **kwargs):
        return await self._send_caption_media("send_animation", *args, **kwargs)

    async def send_document(self, *args, **kwargs):
        return await self._send_caption_media("send_document", *args, **kwargs)

    async def send_voice(self, *args, **kwargs):
        return await self._send_caption_media("send_voice", *args, **kwargs)

    async def edit_message_caption(self, *args, **kwargs):
        caption = kwargs.get("caption")
        if isinstance(caption, str):
            kwargs["caption"] = rich_ui.quote_html(rich_ui.font_html(caption))
        markup = kwargs.get("reply_markup")
        if markup is not None:
            kwargs["reply_markup"] = rich_ui.font_markup(markup)
        return await super().edit_message_caption(*args, **kwargs)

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
