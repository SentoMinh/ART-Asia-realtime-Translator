"""Detect standalone spoken expressions such as haizz, ummm, oh and hahaha.

Only standalone expression lines match; ordinary words, greetings and sentences that merely
contain an expression do not. Some short interjections are inherently ambiguous on their own
and are accepted only when the whole line is that interjection. The toggle in Settings
decides whether these lines are kept.
"""
from __future__ import annotations

import re
import unicodedata

# Normalized (NFC, casefold, spaces/punctuation removed) expression tokens.
_TOKENS = frozenset((
    # English / Vietnamese (mostly Latin interjections, sighs and laughter)
    "haizz", "haiz", "hazz", "haizzz", "haizzzz",
    "um", "umm", "ummm", "ummmm", "uh", "uhh", "uhm", "uhmm", "uhmmm",
    "er", "erm", "err", "ermm",
    "hm", "hmm", "hmmm", "hmmmm", "mm", "mmm", "mmmm", "mhm", "mhmm",
    "huh", "huhh", "ah", "ahh", "ahhh", "ahhhh", "eh", "ehh", "ehhh",
    "oh", "ooh", "ohh", "ohhh", "ohhhh", "oohh",
    "wow", "whoa", "woah", "oops", "ouch", "yay", "yikes", "ew", "meh", "ugh",
    "argh", "agh", "phew", "ahem", "pfft", "tsk", "shh", "hush",
    "hah", "heh", "huhu", "hihi", "hehe", "hoho", "hì", "hí", "hìhì", "híhí",
    "hahaha", "hahahaha", "hahahahaha", "lol", "lmao", "rofl", "kekeke",
    "ơ", "ủa", "ồ", "à", "á", "ối", "ôi", "chao", "trời", "giời",
    "trờiơi", "chaoơi", "chời", "chờiơi", "trờiđất", "trờiđấtơi",
    "úi", "uí", "uầy", "hầy", "hây", "hờ", "ơi",
    "ê", "ừ", "ừm", "ờ", "ờm", "hử", "hả", "hứ", "hừ", "chà", "chậc", "chặc", "gớm",
    # Chinese
    "哈", "呵", "嘿", "嘻", "啊", "哦", "噢", "喔", "唉", "哎", "诶", "嗯",
    "呃", "额", "哇", "呜", "哼", "咦", "切", "呀", "哟", "噗", "唔", "欸",
    "哎呀", "哎哟", "哎呦", "天啊", "天哪", "天呐", "我的天", "我的天哪",
    "哇塞", "呜呜", "哈哈", "呵呵", "嘿嘿", "嘻嘻", "噗嗤", "嘤", "嘤嘤",
    # Japanese
    "あ", "え", "お", "う", "へ", "ん", "ああ", "ええ", "おお", "うん", "ううん", "はあ",
    "へえ", "ふう", "ふん", "わあ", "あの", "えっと", "ええと", "まあ", "まぁ",
    "やだ", "うわ", "うわっ", "おい", "ねえ", "へへ", "ふふ", "あはは", "うふふ", "おほほ",
    "あっ", "えっ", "おっと", "よし", "あら", "あれ", "ははは", "おや", "あれれ",
    # Korean
    "아이고", "아이구", "어머", "어머나", "세상에", "에휴", "에이", "하아", "하하",
    "하하하", "헤헤", "히히", "흐흐", "크크", "큭큭", "허허", "후후", "호호", "헐", "앗",
    "음", "으음", "어", "아", "오", "와", "우와", "와아", "와우", "야호",
    "헉", "휴", "야", "자", "응", "응응",
    "아아", "어어", "오오", "아야", "으아", "아휴", "에구", "아이쿠", "힝", "잉", "엉",
    "얍", "엥", "웅", "앙",
))
# Repeated laughter/sigh patterns for Latin, CJK and Hangul jamo (symbols, not letters).
_PATTERNS = tuple(re.compile(pattern) for pattern in (
    r"ha?i*z+",                       # haiz, haizz, hazz...
    r"a?(?:ha|he|hi|ho|hu|h){2,}a*",  # haha(a), ahaha, hehe, hihi, hoho...
    r"u?h?m+",                        # um, ummm, hmm, uhm...
    r"o+h+", r"a+h+", r"e+h+", r"u+h+",
    r"h{2,}", r"k{2,}",
    r"\u314b+", r"\u314e+", r"\u3160+", r"\u315c+",   # ㅋㅋ, ㅎㅎ, ㅠㅠ, ㅜㅜ
    r"\ud558{2,}", r"\ud5c8{2,}", r"\ud638{2,}", r"\ud6c4{2,}",  # 하하, 허허, 호호, 후후
    r"哈+", r"呵+", r"嘿+", r"嘻+", r"呜+", r"嗯+", r"啊+", r"哦+",
    r"噢+", r"喔+", r"唉+", r"哎+", r"咦+", r"哇+", r"呀+", r"哟+", r"噗+",
))
_ORDERED_TOKENS = tuple(sorted(_TOKENS, key=len, reverse=True))
_MAX_LETTERS = 40
# Lexical words that merely concatenate short tokens; they are not standalone expressions.
_REJECT = frozenset(("嘻哈", "야자", "자야"))
_KANA_TRANSLATION = str.maketrans({
    **{src: dst for src, dst in zip("ぁぃぅぇぉ", "あいうえお")},
    **{src: dst for src, dst in zip("ァィゥェォ", "アイウエオ")},
    "\u30fc": None,   # long vowel mark: あー -> あ, うーん -> うん
})


def _letters(text: str) -> str:
    normalized = unicodedata.normalize("NFC", text).casefold().translate(_KANA_TRANSLATION)
    return "".join(ch for ch in normalized
                   if ch.isalpha() or unicodedata.category(ch) == "Lo")


def is_expression(text: str) -> bool:
    """True when every letter in `text` forms standalone expression tokens/laughter/sighs."""
    if not isinstance(text, str):
        return False
    if any(ch.isdigit() or unicodedata.category(ch).startswith("N") for ch in text):
        return False
    letters = _letters(text)
    if not letters or len(letters) > _MAX_LETTERS or letters in _REJECT:
        return False
    if letters in _TOKENS:
        return True
    memo: dict[int, bool] = {}

    def parse(start: int) -> bool:
        if start == len(letters):
            return True
        if start in memo:
            return memo[start]
        memo[start] = False
        for token in _ORDERED_TOKENS:
            if letters.startswith(token, start) and parse(start + len(token)):
                memo[start] = True
                return True
        for pattern in _PATTERNS:
            match = pattern.match(letters, start)
            if match and match.end() > start and parse(match.end()):
                memo[start] = True
                return True
        return False

    return parse(0)
