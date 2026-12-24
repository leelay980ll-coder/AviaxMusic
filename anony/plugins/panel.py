# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic

from pyrogram import enums, filters, types

from anony import anon, app, db, lang, queue
from anony.helpers import buttons, can_manage_vc
from anony.plugins.play import play_hndlr


def _is_photo(message: types.Message) -> bool:
    return bool(message and message.photo)


async def _edit_panel(query: types.CallbackQuery, text: str, markup=None):
    if _is_photo(query.message):
        return await query.edit_message_caption(caption=text, reply_markup=markup)
    return await query.edit_message_text(text=text, reply_markup=markup)


@app.on_callback_query(filters.regex(r"^panel (home|play|audio|video|queue|settings)$") & ~app.bl_users)
@lang.language()
async def panel_navigation(_, query: types.CallbackQuery):
    action = query.data.split()[1]
    chat = query.message.chat
    user_id = query.from_user.id

    if action == "home":
        await query.answer()
        return await _edit_panel(
            query,
            f"<b>{app.name}</b>\n\n<i>Choose an option from the Rich Panel below.</i>",
            buttons.home_markup(user_id in app.sudoers),
        )

    if action == "play":
        await query.answer()
        return await _edit_panel(
            query,
            "<b>🎵 Music Control Panel</b>\n\n<i>Choose a playback action.</i>",
            buttons.play_panel(),
        )

    if action in ("audio", "video"):
        if chat.type == enums.ChatType.PRIVATE:
            return await query.answer("Music playback is available in groups only.", show_alert=True)
        mode = "video" if action == "video" else "audio"
        db.set_panel_input(chat.id, user_id, mode)
        await query.answer()
        return await _edit_panel(
            query,
            f"<b>{'🎬 Video' if mode == 'video' else '🎵 Audio'} Play</b>\n\n"
            "Send the song name or YouTube link now.\n"
            "Your next text message will be used for this request.",
            buttons.play_panel(),
        )

    if action == "queue":
        if chat.type == enums.ChatType.PRIVATE:
            return await query.answer("Queue is available in groups only.", show_alert=True)
        if not await db.get_call(chat.id):
            return await query.answer("No active stream in this group.", show_alert=True)
        current = queue.get_current(chat.id)
        items = queue.get_queue(chat.id)
        if items:
            items = items[1:]
        text = "<b>📃 Queue Panel</b>\n\n"
        if current:
            text += f"<b>Now:</b> <a href={current.url}>{current.title[:60]}</a>\n"
        if items:
            text += "\n<b>Up next:</b>\n" + "\n".join(
                f"{i}. {item.title[:60]}" for i, item in enumerate(items[:15], 1)
            )
        else:
            text += "\n<i>No tracks are waiting.</i>"
        await query.answer()
        return await _edit_panel(
            query,
            text,
            buttons.ikm([[buttons.ikb(text="#p ↩ Music", callback_data="panel play")]]),
        )

    if action == "settings":
        if chat.type == enums.ChatType.PRIVATE:
            return await query.answer("Chat settings are available in groups only.", show_alert=True)
        admin_only = await db.get_play_mode(chat.id)
        cmd_delete = await db.get_cmd_delete(chat.id)
        language = await db.get_lang(chat.id)
        await query.answer()
        return await _edit_panel(
            query,
            f"<b>⚙ {chat.title} Settings</b>\n\nChoose a setting to change.",
            buttons.settings_markup(query.lang, admin_only, cmd_delete, language, chat.id),
        )


@app.on_callback_query(filters.regex(r"^panel admin$") & app.sudoers)
async def panel_admin(_, query: types.CallbackQuery):
    await query.answer()
    return await _edit_panel(
        query,
        "<b>🛠 Admin Panel</b>\n\nManage Bot UI and logging from Rich Buttons.",
        buttons.admin_markup(),
    )


@app.on_callback_query(filters.regex(r"^owner_config(?:\s+[A-Z_]+)?$") & filters.user(app.owner))
async def owner_config(_, query: types.CallbackQuery):
    parts = query.data.split(maxsplit=1)
    if len(parts) == 1:
        await query.answer()
        return await _edit_panel(
            query,
            "<b>⚙ Owner Settings</b>\n\n"
            "Choose a setting. Secrets such as BOT_TOKEN, MONGO_URL, SESSION, "
            "API_HASH and API_KEY are intentionally not editable from Telegram.",
            buttons.owner_config_markup(),
        )

    key = parts[1].strip()
    if key in {"DEFAULT_THUMB", "PING_IMG", "START_IMG", "PLAY_IMG"}:
        db.set_panel_input(query.message.chat.id, query.from_user.id, f"image:{key}")
        await query.answer()
        return await _edit_panel(
            query,
            f"<b>🖼 Edit {key}</b>\n\n"
            "Send the new image as a Telegram photo in this private chat.\n"
            "The photo file ID will be saved securely; no external link is needed.\n"
            "Send /cancel to cancel this change.",
            buttons.owner_config_markup(),
        )
    db.set_panel_input(query.message.chat.id, query.from_user.id, f"config:{key}")
    await query.answer()
    return await _edit_panel(
        query,
        f"<b>⚙ Edit {key}</b>\n\n"
        "Send the new value as your next private message.\n"
        "Send /cancel to cancel this change.",
        buttons.owner_config_markup(),
    )


@app.on_callback_query(filters.regex(r"^panel logger$") & app.sudoers)
@lang.language()
async def panel_logger(_, query: types.CallbackQuery):
    enabled = await db.get_logger()
    await query.answer()
    return await _edit_panel(
        query,
        f"<b>{app.name}</b>\n\n{query.lang['logger_status'].format('ON' if enabled else 'OFF')}",
        buttons.logger_markup(query.lang, enabled),
    )


@app.on_callback_query(filters.regex(r"^panel (pause|resume|skip|stop)$") & ~app.bl_users)
@lang.language()
@can_manage_vc
async def panel_controls(_, query: types.CallbackQuery):
    action = query.data.split()[1]
    chat_id = query.message.chat.id
    if not await db.get_call(chat_id):
        return await query.answer(query.lang["not_playing"], show_alert=True)

    if action == "pause":
        await anon.pause(chat_id)
    elif action == "resume":
        await anon.resume(chat_id)
    elif action == "skip":
        await anon.play_next(chat_id)
    elif action == "stop":
        await anon.stop(chat_id)

    await query.answer(query.lang.get("processing", "Processing..."))
    return await _edit_panel(
        query,
        f"<b>🎵 Music Control Panel</b>\n\n<b>Action:</b> {action.title()}\n\nChoose another action below.",
        buttons.play_panel(),
    )


@app.on_message(filters.text & ~app.bl_users, group=2)
@lang.language()
async def panel_text_input(_, message: types.Message):
    if not message.text:
        return
    pending = db.get_panel_input(message.chat.id, message.from_user.id)
    if not pending or pending.get("query"):
        return

    if message.text.strip().lower() == "/cancel":
        db.pop_panel_input(message.chat.id, message.from_user.id)
        return await message.reply_text(
            "<b>Change cancelled.</b>",
            reply_markup=buttons.owner_config_markup(),
        )

    if message.text.startswith("/"):
        return

    if pending["mode"].startswith("config:"):
        key = pending["mode"].split(":", 1)[1]
        db.pop_panel_input(message.chat.id, message.from_user.id)
        try:
            await db.set_runtime_config(key, message.text.strip())
        except (TypeError, ValueError):
            return await message.reply_text(
                "<b>Invalid value.</b>\n\n"
                "Please send a valid value and try again from Owner Settings.",
                reply_markup=buttons.owner_config_markup(),
            )
        return await message.reply_text(
            f"<b>✅ {key} updated successfully.</b>",
            reply_markup=buttons.owner_config_markup(),
        )

    db.set_panel_input(
        message.chat.id,
        message.from_user.id,
        pending["mode"],
        query=message.text.strip(),
    )
    return await play_hndlr(
        _,
        message,
        video=pending["mode"] == "video",
    )
