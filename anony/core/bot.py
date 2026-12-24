# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


import pyrogram

from anony import config, logger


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

    @staticmethod
    def _format_ui_text(text):
        if not text or not isinstance(text, str) or "<blockquote" in text:
            return text
        return f"<blockquote expandable>{text}</blockquote>"

    async def send_message(self, chat_id, text, *args, **kwargs):
        sent = await super().send_message(
            chat_id, self._format_ui_text(text), *args, **kwargs
        )
        try:
            from anony import db
            if await db.get_cmd_delete(chat_id):
                await db.remember_bot_message(chat_id, sent.id)
        except Exception:
            pass
        return sent

    async def send_photo(self, chat_id, photo, *args, **kwargs):
        if args and isinstance(args[0], str):
            args = (self._format_ui_text(args[0]), *args[1:])
        if kwargs.get("caption"):
            kwargs["caption"] = self._format_ui_text(kwargs["caption"])
        sent = await super().send_photo(chat_id, photo, *args, **kwargs)
        try:
            from anony import db
            if await db.get_cmd_delete(chat_id):
                await db.remember_bot_message(chat_id, sent.id)
        except Exception:
            pass
        return sent

    async def edit_message_text(self, chat_id, message_id, text, *args, **kwargs):
        return await super().edit_message_text(
            chat_id, message_id, self._format_ui_text(text), *args, **kwargs
        )

    async def edit_message_caption(self, chat_id, message_id, caption, *args, **kwargs):
        return await super().edit_message_caption(
            chat_id, message_id, self._format_ui_text(caption), *args, **kwargs
        )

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
