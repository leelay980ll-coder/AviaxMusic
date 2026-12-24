# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic

import asyncio
from pyrogram import enums, filters, types

from anony import app, config, db, lang
from anony.helpers import buttons, utils


@app.on_message(filters.command(["help"]) & filters.private & ~app.bl_users)
@lang.language()
async def _help(_, m: types.Message):
    await m.reply_text(
        text=m.lang["help_menu"],
        reply_markup=buttons.help_markup(m.lang),
    )


@app.on_message(filters.command(["start"]))
@lang.language()
async def start(_, message: types.Message):
    if message.from_user.id in app.bl_users and message.from_user.id not in db.notified:
        return await message.reply_text(message.lang["bl_user_notify"])

    if len(message.command) > 1 and message.command[1] == "help":
        return await _help(_, message)

    private = message.chat.type == enums.ChatType.PRIVATE
    _text = (
        message.lang["start_pm"].format(message.from_user.first_name, app.name)
        if private
        else message.lang["start_gp"].format(app.name)
    )

    creator_username = None
    try:
        creator = await app.get_users(config.CREATOR_ID)
        creator_username = creator.username
    except Exception:
        pass

    key = buttons.start_key(
        message.lang,
        private,
        admin=message.from_user.id in app.sudoers,
        creator_username=creator_username,
    )
    await message.reply_photo(
        photo=await db.get_start_image(),
        caption=_text,
        reply_markup=key,
    )

    if private:
        if await db.is_user(message.from_user.id):
            return
        await utils.send_log(message)
        await db.add_user(message.from_user.id)
    else:
        if await db.is_chat(message.chat.id):
            return
        await utils.send_log(message, True)
        await db.add_chat(message.chat.id)


@app.on_message(filters.command(["playmode", "settings"]) & filters.group & ~app.bl_users)
@lang.language()
async def settings(_, message: types.Message):
    admin_only = await db.get_play_mode(message.chat.id)
    cmd_delete = await db.get_cmd_delete(message.chat.id)
    _language = await db.get_lang(message.chat.id)
    await message.reply_text(
        text=message.lang["start_settings"].format(message.chat.title),
        reply_markup=buttons.settings_markup(
            message.lang, admin_only, cmd_delete, _language, message.chat.id
        ),
    )


@app.on_message(filters.new_chat_members, group=7)
@lang.language()
async def _new_member(_, message: types.Message):
    if message.chat.type != enums.ChatType.SUPERGROUP:
        return await message.chat.leave()

    await asyncio.sleep(3)
    for member in message.new_chat_members:
        if member.id == app.id:
            if await db.is_chat(message.chat.id):
                return
            await utils.send_log(message, True)
            await db.add_chat(message.chat.id)


@app.on_message(filters.photo & app.sudoers, group=18)
async def _set_image(_, message: types.Message):
    pending = db.get_panel_input(message.chat.id, message.from_user.id)
    if not pending or not pending.get("mode", "").startswith("image:"):
        return

    key = pending["mode"].split(":", 1)[1]
    db.pop_panel_input(message.chat.id, message.from_user.id)
    file_id = message.photo.file_id
    if key == "START_IMG":
        await db.set_start_image(file_id)
    else:
        await db.set_runtime_config(key, file_id)
    await message.reply_text(
        f"<b>✅ {key} updated.</b>\n\n"
        "Telegram photo file ID ကို သိမ်းပြီး runtime မှာ အသုံးပြုနေပါပြီ။"
        + ("\nSend /start again to preview the new image." if key == "START_IMG" else "")
    )
