"""Optional text decoration. No model calls, voice analysis, or changes to raw utterances."""
from __future__ import annotations

import re
import unicodedata


_EMOJI = re.compile(r"[\U0001f000-\U0001faff\u2600-\u27bf]")
_CLOSERS = '\"\'”’」』）)'
_EMPHASIS = re.compile(r"[!?！？]+$")
# Whole words for Latin scripts; explicit words/phrases for unspaced scripts.
# These are playful text cues, not a claim about the speaker's emotional state.
_CUES = tuple((icon, re.compile(pattern, re.IGNORECASE)) for icon, pattern in (
    ("🐱", r"(?<!\w)(?:cats?|kittens?|kitty|kitties|mèo)(?!\w)|(?<!熊)[猫貓](?!头鹰|頭鷹)|ねこ|ネコ|고양이"),
    ("🐶", r"(?<!\w)(?:dogs?|pupp(?:y|ies)|doggo|chó|cún)(?!\w)|(?<![热熱])[狗犬]|いぬ|イヌ|강아지"),
    ("😄", r"(?<!\w)(?:(?:ha){2,}|(?:he){2,}|lol|lmao)(?!\w)|哈哈|ㅋㅋ|ㅎㅎ"),
    ("😊", r"(?<!\w)(?:yay|hooray|i(?:'m| am) happy|vui quá)(?!\w)|好开心|好開心|嬉しい|기뻐"),
    ("😢", r"(?<!\w)(?:i(?:'m| am) sad|buồn quá|tôi buồn)(?!\w)|我很难过|我很難過|悲しい|슬퍼"),
    ("☕", r"(?<!\w)(?:coffee|cà phê)(?!\w)|咖啡|コーヒー|커피"),
    ("🎵", r"(?<!\w)(?:music|nhạc)(?!\w)|音乐|音樂|音楽|음악"),
    ("🍕", r"(?<!\w)pizza(?!\w)|披萨|披薩|ピザ|피자"),
))


def expressive_text(text: str, original: str = "", *, limit: int | None = None) -> str:
    """Keep source ?/! and append at most one unambiguous text-cue emoji.

    Existing emoji text is left alone. With a chatbox limit, additions use spare
    space only; words are never shortened to fit decoration. Non-BMP emoji count
    as two UTF-16 units so the decoration also fits Windows/Unity string budgets.
    """
    if not text.strip() or _EMOJI.search(text):
        return text

    def fits(candidate: str) -> bool:
        return limit is None or len(candidate.encode("utf-16-le")) // 2 <= limit

    source_end = original.rstrip().rstrip(_CLOSERS)
    emphasis = _EMPHASIS.search(source_end)
    body = text.rstrip(_CLOSERS)
    closing = text[len(body):]
    if emphasis and body and not body.endswith(("?", "!", "？", "！", "…", "...")):
        candidate = body.rstrip(".。") + emphasis[0][:3] + closing
        if fits(candidate):
            text = candidate

    cues = unicodedata.normalize("NFC", original or text)
    icons = [icon for icon, pattern in _CUES if pattern.search(cues)]
    if len(icons) == 1:
        candidate = text + " " + icons[0]
        if fits(candidate):
            text = candidate
    return text
