"""Global UI formatting for AviaxMusic, with native Kurigram Rich Message support.

If the installed client/server does not accept Rich Messages, callers fall back to
ordinary HTML messages while retaining the font, blockquotes and styled buttons.
"""
from __future__ import annotations

import html
import re

import pyrogram


_LATIN_FONT = {**{65 + i: 0x1D5A0 + i for i in range(26)}, **{97 + i: 0x1D5BA + i for i in range(26)}}
_TAG = re.compile(r"(<[^>]+>)")
_TAG_NAME = re.compile(r"</?\s*([a-zA-Z-]+)")
_KEEP = re.compile(r"(https?://\S+|\bt\.me/\S+|@\w+|(?<!\S)/[A-Za-z0-9_]+|&#?\w+;)")


def _font_text(value: str) -> str:
    return "".join(part if i % 2 else part.translate(_LATIN_FONT) for i, part in enumerate(_KEEP.split(value)))


def font_html(value: str) -> str:
    """Change visible Latin letters only; preserve HTML tags/attributes and code."""
    out: list[str] = []
    code_depth = 0
    for part in _TAG.split(value):
        if part.startswith("<") and _TAG.fullmatch(part):
            match = _TAG_NAME.match(part)
            if match and match.group(1).lower() in {"code", "pre"}:
                code_depth += -1 if part.startswith("</") else 1
            out.append(part)
        else:
            out.append(part if code_depth > 0 else _font_text(part))
    return "".join(out)


def _quote_body(value: str) -> str:
    """Put all non-empty content in Telegram's native blockquote, unless quoted already."""
    if "<blockquote" in value.lower() or "<pre" in value.lower():
        return value
    stripped = value.strip()
    return f"<blockquote>{stripped}</blockquote>" if stripped else value


def quote_html(value: str) -> str:
    """Public formatter used by media captions and the standard-message fallback."""
    return _quote_body(value)


def _button_markup(markup) -> str | None:
    """Convert a simple inline keyboard to Rich Message button rows.

    Unsupported button kinds return None so the caller can safely use the regular
    inline keyboard instead.
    """
    if not isinstance(markup, pyrogram.types.InlineKeyboardMarkup):
        return ""
    rows = []
    for row in markup.inline_keyboard:
        buttons = []
        for button in row:
            data = {key: value for key, value in vars(button).items() if key != "_client" and value is not None}
            text = html.escape(_font_text(data.get("text") or "•"), quote=False)
            style = getattr(data.get("style"), "value", data.get("style")) or "primary"
            if style not in {"primary", "success", "danger", "link"}:
                style = "primary"
            if data.get("callback_data") is not None:
                value = data["callback_data"]
                if isinstance(value, bytes):
                    value = value.decode("utf-8", errors="replace")
                attr = f'type="callback_data" data="{html.escape(str(value), quote=True)}"'
            elif data.get("url"):
                attr = f'type="url" url="{html.escape(str(data["url"]), quote=True)}"'
            else:
                return None
            buttons.append(f'<tg-button {attr} style="{style}">{text}</tg-button>')
        if buttons:
            rows.append('<tg-button-row align="center">' + "".join(buttons) + "</tg-button-row>")
    return "<hr/>".join(rows)


def rich_html(text: str, markup=None) -> str | None:
    buttons = _button_markup(markup)
    if buttons is None:
        return None
    body = font_html(text)
    body = _quote_body(body)
    if buttons:
        body += "<hr/>" + buttons
    return body


def font_markup(markup):
    """Return an inline keyboard with the requested font; preserve its semantics."""
    if not isinstance(markup, pyrogram.types.InlineKeyboardMarkup):
        return markup
    rows = []
    for row in markup.inline_keyboard:
        new_row = []
        for button in row:
            data = {key: value for key, value in vars(button).items() if key != "_client" and value is not None}
            data["text"] = _font_text(data.get("text") or "")
            new_row.append(pyrogram.types.InlineKeyboardButton(**data))
        rows.append(new_row)
    return pyrogram.types.InlineKeyboardMarkup(rows)


def rich_input(text: str, markup=None):
    value = rich_html(text, markup)
    if value is None:
        return None
    return pyrogram.types.InputRichMessage(html=value)
