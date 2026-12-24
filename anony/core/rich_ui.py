"""Global UI formatting for AviaxMusic's native Kurigram Rich Messages and buttons."""
from __future__ import annotations

import html
import re

import pyrogram


_LATIN_FONT = {**{65 + i: 0x1D5A0 + i for i in range(26)}, **{97 + i: 0x1D5BA + i for i in range(26)}}
_BUTTON_PAD = "\u3164"
_TAG = re.compile(r"(<[^>]+>)")
_TAG_NAME = re.compile(r"</?\s*([a-zA-Z-]+)")
_KEEP = re.compile(r"(https?://\S+|\bt\.me/\S+|@\w+|(?<!\S)/[A-Za-z0-9_]+|&#?\w+;)")


def _font_text(value: str) -> str:
    """Apply the requested Latin typeface without adding any letter spacing."""
    value = re.sub(r"[ \t]{2,}", " ", value)
    return "".join(part if i % 2 else part.translate(_LATIN_FONT) for i, part in enumerate(_KEEP.split(value)))


def _button_label(value: str) -> str:
    """Style and visually widen every button with invisible Hangul fillers."""
    label = _font_text(value or "•")
    return f"{_BUTTON_PAD}{label}{_BUTTON_PAD}"


def font_html(value: str) -> str:
    """Change visible Latin letters only; preserve tags, code and authored line breaks."""
    out: list[str] = []
    code_depth = 0
    for part in _TAG.split(value):
        if part.startswith("<") and _TAG.fullmatch(part):
            match = _TAG_NAME.match(part)
            if match and match.group(1).lower() in {"code", "pre"}:
                code_depth += -1 if part.startswith("</") else 1
            out.append(part)
        elif code_depth > 0:
            out.append(part)
        else:
            # Explicit HTML breaks keep paragraphs/lines readable in Rich HTML too.
            part = part.replace("\r\n", "\n").replace("\r", "\n")
            part = _font_text(part)
            part = re.sub(r"\n[ \t]*\n+", "<br/><br/>", part)
            part = part.replace("\n", "<br/>")
            out.append(part)
    return "".join(out)


def _quote_body(value: str) -> str:
    """Put all non-empty content in Telegram's native blockquote, unless quoted already."""
    if "<blockquote" in value.lower() or "<pre" in value.lower():
        return value
    stripped = value.strip()
    return f"<blockquote>{stripped}</blockquote>" if stripped else value


def quote_html(value: str) -> str:
    """Compatibility helper that wraps non-empty HTML text in a blockquote."""
    return _quote_body(value)


def _button_rows(markup):
    """Pair adjacent single-button rows so menus use more horizontal space."""
    rows = []
    singles = []

    def flush_singles():
        nonlocal singles
        for index in range(0, len(singles), 2):
            rows.append(singles[index:index + 2])
        singles = []

    for row in markup.inline_keyboard:
        if len(row) == 1:
            singles.append(row[0])
        else:
            flush_singles()
            rows.append(list(row))
    flush_singles()
    return rows


def _button_markup(markup) -> str | None:
    """Convert a simple inline keyboard to Rich Message button rows."""
    if not isinstance(markup, pyrogram.types.InlineKeyboardMarkup):
        return ""
    rows = []
    for row in _button_rows(markup):
        buttons = []
        for button in row:
            data = {key: value for key, value in vars(button).items() if key != "_client" and value is not None}
            text = html.escape(_button_label(data.get("text") or "•"), quote=False)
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
            elif data.get("copy_text") is not None:
                copied = getattr(data["copy_text"], "text", data["copy_text"])
                attr = f'type="copy_text" text="{html.escape(str(copied), quote=True)}"'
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
    """Return a compact, reflowed inline keyboard while preserving button behavior."""
    if not isinstance(markup, pyrogram.types.InlineKeyboardMarkup):
        return markup
    rows = []
    for row in _button_rows(markup):
        new_row = []
        for button in row:
            data = {key: value for key, value in vars(button).items() if key != "_client" and value is not None}
            data["text"] = _button_label(data.get("text") or "")
            new_row.append(pyrogram.types.InlineKeyboardButton(**data))
        rows.append(new_row)
    return pyrogram.types.InlineKeyboardMarkup(rows)


def rich_input(text: str, markup=None):
    value = rich_html(text, markup)
    if value is None:
        return None
    return pyrogram.types.InputRichMessage(html=value)
