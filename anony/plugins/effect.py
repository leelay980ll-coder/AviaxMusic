from pyrogram import filters, types

from anony import anon, app, config, db, lang, queue
from anony.helpers import can_manage_vc


@app.on_message(filters.command(["9d"]) & filters.group & ~app.bl_users)
@lang.language()
@can_manage_vc
async def _nine_d(_, m: types.Message):
    arg = m.command[1].lower() if len(m.command) > 1 else ""
    if arg not in ("on", "off"):
        return await m.reply_text("Usage: /9d on | /9d off")

    chat_id = m.chat.id
    if arg == "on" and not config.NINE_D_ENABLED:
        anon.no_9d.add(chat_id)
        return await m.reply_text("9D is turned off for stability.")
    if arg == "on":
        anon.no_9d.discard(chat_id)
    else:
        anon.no_9d.add(chat_id)

    sent = await m.reply_text(f"9D: {arg}")
    # Apply to the current song from the same position.
    media = queue.get_current(chat_id)
    if media and await db.get_call(chat_id) and await db.playing(chat_id):
        if media.duration_sec and media.time > 1:
            await anon.play_media(chat_id, sent, media, media.time)
