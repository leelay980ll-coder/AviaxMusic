# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.

from pyrogram import filters, types

from anony import app, db


@app.on_message(filters.all, group=-100)
async def _cleanup_previous_messages(_, message: types.Message):
    """Delete previous user/bot messages when chat auto-delete is enabled."""
    if not message.from_user or not message.chat:
        return
    try:
        if not await db.get_cmd_delete(message.chat.id):
            return
        old_ids = await db.clear_bot_messages(message.chat.id)
        if old_ids:
            await app.delete_messages(message.chat.id, old_ids, revoke=True)
        await message.delete()
    except Exception:
        pass
