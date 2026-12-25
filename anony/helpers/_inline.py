# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


import re

from pyrogram import enums, types

from anony import app, config, lang
from anony.core.lang import lang_codes


class Inline:
    def __init__(self):
        self.ikm = types.InlineKeyboardMarkup
        self._button_type = types.InlineKeyboardButton
        self.ikb = self._styled_button

    def _styled_button(self, **kwargs):
        """Build a button and translate DaxCloud markers: #p/#g/#r."""
        text = kwargs.get("text", "")
        match = re.match(r"^#([pgr])\s+(.*)$", text, flags=re.IGNORECASE | re.DOTALL)
        button_style = getattr(enums, "ButtonStyle", None)
        if not match:
            if button_style is None or "style" in kwargs:
                return self._button_type(**kwargs)
            try:
                return self._button_type(style=getattr(button_style, "PRIMARY"), **kwargs)
            except (TypeError, ValueError, AttributeError):
                return self._button_type(**kwargs)

        style_name = {"p": "PRIMARY", "g": "SUCCESS", "r": "DANGER"}[match.group(1).lower()]
        kwargs["text"] = match.group(2)
        if button_style is None:
            return self._button_type(**kwargs)
        try:
            return self._button_type(style=getattr(button_style, style_name), **kwargs)
        except (TypeError, ValueError):
            # Older Pyrogram/Kurigram builds do not expose Bot API 9.4 styles.
            return self._button_type(**kwargs)

    def cancel_dl(self, text) -> types.InlineKeyboardMarkup:
        return self.ikm([[self.ikb(text=text, callback_data=f"cancel_dl")]])

    def controls(
        self,
        chat_id: int,
        status: str = None,
        timer: str = None,
        remove: bool = False,
    ) -> types.InlineKeyboardMarkup:
        keyboard = []
        if status:
            keyboard.append(
                [self.ikb(text=status, callback_data=f"controls status {chat_id}")]
            )
        elif timer:
            keyboard.append(
                [self.ikb(text=timer, callback_data=f"controls status {chat_id}")]
            )

        if not remove:
            keyboard.append(
                [
                    self.ikb(text="#g ▷", callback_data=f"controls resume {chat_id}"),
                    self.ikb(text="#p II", callback_data=f"controls pause {chat_id}"),
                    self.ikb(text="#p ⥁", callback_data=f"controls replay {chat_id}"),
                    self.ikb(text="#p ‣‣I", callback_data=f"controls skip {chat_id}"),
                    self.ikb(text="#r ▢", callback_data=f"controls stop {chat_id}"),
                ]
            )
        return self.ikm(keyboard)

    def help_markup(
        self, _lang: dict, back: bool = False
    ) -> types.InlineKeyboardMarkup:
        if back:
            rows = [
                [
                    self.ikb(text=_lang["back"], callback_data="help back"),
                    self.ikb(text=_lang["close"], callback_data="help close"),
                ],
                [self.ikb(text="#p 🏠 Main Menu", callback_data="panel home")],
            ]
        else:
            cbs = ["admins", "auth", "blist", "lang", "ping", "play", "queue", "stats", "sudo"]
            buttons = [
                self.ikb(text=_lang[f"help_{i}"], callback_data=f"help {cb}")
                for i, cb in enumerate(cbs)
            ]
            rows = [buttons[i : i + 3] for i in range(0, len(buttons), 3)]

        return self.ikm(rows)

    def lang_markup(self, _lang: str) -> types.InlineKeyboardMarkup:
        langs = lang.get_languages()

        buttons = [
            self.ikb(
                text=f"{name} ({code}) {'✔️' if code == _lang else ''}",
                callback_data=f"lang_change {code}",
            )
            for code, name in langs.items()
        ]
        rows = [buttons[i : i + 2] for i in range(0, len(buttons), 2)]
        rows.append([self.ikb(text="#p 🏠 Main Menu", callback_data="panel home")])
        return self.ikm(rows)

    def ping_markup(self, text: str) -> types.InlineKeyboardMarkup:
        return self.ikm([[self.ikb(text=text, url=config.SUPPORT_CHAT)]])

    def play_queued(
        self, chat_id: int, item_id: str, _text: str
    ) -> types.InlineKeyboardMarkup:
        return self.ikm(
            [
                [
                    self.ikb(
                        text="#p ➕ Add Me",
                        url=f"https://t.me/{app.username}?startgroup=true",
                    ),
                    self.ikb(
                        text="#r 🗑 Delete",
                        callback_data=f"queue delete {chat_id} {item_id}",
                    ),
                ]
            ]
        )

    def queue_markup(
        self, chat_id: int, _text: str, playing: bool
    ) -> types.InlineKeyboardMarkup:
        _action = "pause" if playing else "resume"
        return self.ikm(
            [[self.ikb(text=f"#p {_text}", callback_data=f"controls {_action} {chat_id} q")]]
        )

    def settings_markup(
        self, lang: dict, admin_only: bool, cmd_delete: bool, language: str, chat_id: int
    ) -> types.InlineKeyboardMarkup:
        return self.ikm(
            [
                [
                    self.ikb(
                        text=lang["play_mode"] + " ➜",
                        callback_data="settings",
                    ),
                    self.ikb(text=lang["help_0"] if admin_only else "Everyone", callback_data="settings play"),
                ],
                [
                    self.ikb(
                        text=lang["cmd_delete"] + " ➜",
                        callback_data="settings",
                    ),
                    self.ikb(text="Delete" if cmd_delete else "Keep", callback_data="settings delete"),
                ],
                [
                    self.ikb(
                        text=lang["language"] + " ➜",
                        callback_data="settings",
                    ),
                    self.ikb(text=lang_codes[language], callback_data="language"),
                ],
                [self.ikb(text="#p 🏠 Main Menu", callback_data="panel home")],
            ]
        )

    def logger_markup(self, lang: dict, enabled: bool) -> types.InlineKeyboardMarkup:
        return self.ikm(
            [
                [
                    self.ikb(text=f"#g {lang['logger_on']}", callback_data="logger on"),
                    self.ikb(text=f"#r {lang['logger_off']}", callback_data="logger off"),
                ]
            ]
        )

    def home_markup(self, admin: bool = False) -> types.InlineKeyboardMarkup:
        rows = [
            [
                self.ikb(text="#g 🎵 Music", callback_data="panel play"),
                self.ikb(text="#p ⚙ Settings", callback_data="panel settings"),
            ],
            [self.ikb(text="#p ℹ Help", callback_data="help")],
        ]
        if admin:
            rows.append([self.ikb(text="#r 🛠 Admin Panel", callback_data="panel admin")])
        return self.ikm(rows)

    def play_panel(self) -> types.InlineKeyboardMarkup:
        return self.ikm(
            [
                [
                    self.ikb(text="#g ▶ Play Audio", callback_data="panel audio"),
                    self.ikb(text="#p 🎬 Play Video", callback_data="panel video"),
                ],
                [
                    self.ikb(text="#p ⏸ Pause", callback_data="panel pause"),
                    self.ikb(text="#g ▶ Resume", callback_data="panel resume"),
                ],
                [
                    self.ikb(text="#p ⏭ Skip", callback_data="panel skip"),
                    self.ikb(text="#r ⏹ Stop", callback_data="panel stop"),
                ],
                [self.ikb(text="#p 📃 Queue", callback_data="panel queue")],
                [self.ikb(text="#p 🏠 Main Menu", callback_data="panel home")],
            ]
        )

    def admin_markup(self) -> types.InlineKeyboardMarkup:
        return self.ikm(
            [
                [
                    self.ikb(text="#g 🖼 Change Image", callback_data="ui image"),
                    self.ikb(text="#p 📝 Logger", callback_data="panel logger"),
                ],
                [self.ikb(text="#p ⚙ Owner Settings", callback_data="owner_config")],
                [
                    self.ikb(text="#p 🖼 Ping Image", callback_data="ui image PING_IMG"),
                    self.ikb(text="#p 🖼 Start Image", callback_data="ui image START_IMG"),
                ],
                [
                    self.ikb(text="#g 🖼 Play Image", callback_data="ui image PLAY_IMG"),
                    self.ikb(text="#p 🖼 Default Thumb", callback_data="ui image DEFAULT_THUMB"),
                ],
                [self.ikb(text="#p 🏠 Main Menu", callback_data="panel home")],
            ]
        )

    def owner_config_markup(self) -> types.InlineKeyboardMarkup:
        fields = [
            ("BOT_NAME", "Bot Name"),
            ("CREATOR_ID", "Creator ID"),
            ("LOGGER_ID", "Logger ID"),
            ("UPDATE_CHANNEL", "Update Channel"),
            ("SUPPORT_CHANNEL", "Support Channel"),
            ("SUPPORT_CHAT", "Support Chat"),
            ("DURATION_LIMIT", "Duration Limit"),
            ("QUEUE_LIMIT", "Queue Limit"),
            ("PLAYLIST_LIMIT", "Playlist Limit"),
            ("AUTO_LEAVE", "Auto Leave"),
            ("AUTO_END", "Auto End"),
            ("THUMB_GEN", "Thumbnail Generator"),
            ("VIDEO_PLAY", "Video Play"),
            ("LANG_CODE", "Language"),
            ("API_URL", "Audio API URL"),
            ("VIDEO_API_URL", "Video API URL"),
            ("COOKIES_URL", "Cookies URL"),
            ("PLAY_IMG", "Play Image"),
            ("DEFAULT_THUMB", "Default Thumb"),
            ("PING_IMG", "Ping Image"),
            ("START_IMG", "Start Image Path"),
        ]
        rows = [
            [
                self.ikb(text=f"#p {label}", callback_data=f"owner_config {key}")
                for key, label in fields[i : i + 2]
            ]
            for i in range(0, len(fields), 2)
        ]
        rows.append([self.ikb(text="#p ↩ Admin Panel", callback_data="panel admin")])
        return self.ikm(rows)

    def start_key(
        self,
        lang: dict,
        private: bool = False,
        admin: bool = False,
        creator_username: str = None,
    ) -> types.InlineKeyboardMarkup:
        rows = [
            [
                self.ikb(
                    text=f"#p {lang['add_me']}",
                    url=f"https://t.me/{app.username}?startgroup=true",
                )
            ],
            [self.ikb(text=f"#r {lang['help']}", callback_data="help")],
            [
                self.ikb(text=f"#p {lang['support']}", url=config.SUPPORT_CHAT),
                self.ikb(text=f"#p {lang['channel']}", url=config.SUPPORT_CHANNEL),
            ],
        ]
        rows += [
            [
                self.ikb(
                    text=f"#g {lang.get('creator', 'Creator')}",
                    url=(
                        f"https://t.me/{creator_username}"
                        if creator_username
                        else f"tg://user?id={config.CREATOR_ID}"
                    ),
                ),
                self.ikb(text=f"#g {lang['language']}", callback_data="language"),
            ]
        ]
        if admin:
            rows.append([self.ikb(text="#p 🖼 Change Start Image", callback_data="ui image START_IMG")])
            rows.append([self.ikb(text="#r 🎛 Main Menu", callback_data="panel home")])
        else:
            rows.append([self.ikb(text="#p 🎛 Main Menu", callback_data="panel home")])
        return self.ikm(rows)

    def yt_key(self, link: str) -> types.InlineKeyboardMarkup:
        return self.ikm(
            [
                [
                    self.ikb(text="❐", copy_text=link),
                    self.ikb(text="Youtube", url=link),
                ],
            ]
        )
