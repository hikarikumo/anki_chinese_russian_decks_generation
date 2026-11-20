"""Safe per-character ruby and tone colors, with contextual readings from entries."""
import html
import re
import unicodedata
from functools import lru_cache
from pypinyin import pinyin, Style
from pypinyin.contrib.tone_convert import to_normal

HAN = re.compile(r'[\u3400-\u4dbf\u4e00-\u9fff\U00020000-\U000323af]+')
MARKS = {'\u0304': 1, '\u0301': 2, '\u030c': 3, '\u0300': 4}

def tone(syllable):
    for c in unicodedata.normalize('NFD', syllable):
        if c in MARKS:
            return MARKS[c]
    return 5

def readings(text):
    return [row[0] for row in pinyin(text, style=Style.TONE, errors=lambda s: list(s))]

def align(text, supplied):
    """Resolve joined pinyin using actual character readings; never discard supplied readings."""
    chars = ''.join(HAN.findall(text))
    value = ''.join(c for c in unicodedata.normalize('NFC', supplied.lower()) if c.isalpha())
    candidates = [list(dict.fromkeys(row)) for row in pinyin(chars, style=Style.TONE, heteronym=True)]
    # Neutral-tone variants occur in context (e.g. 坐下 zuò xia).
    candidates = [list(dict.fromkeys(row + [to_normal(s, v_to_u=True) for s in row])) for row in candidates]
    @lru_cache(None)
    def walk(i, offset):
        if i == len(chars):
            return () if offset == len(value) else None
        for syllable in candidates[i]:
            if value.startswith(syllable, offset):
                rest = walk(i+1, offset+len(syllable))
                if rest is not None:
                    return (syllable,)+rest
        return None
    result = walk(0,0)
    if result is None:
        raise ValueError(f'Не удалось сопоставить иероглифы и пиньинь: {text!r} / {supplied!r}. Используйте пиньинь с диакритикой и словарными тонами.')
    return list(result)

def colored(syllables):
    return ' '.join(f'<span class="tone{tone(s)}">{html.escape(s)}</span>' for s in syllables)

def ruby(text, overrides=None):
    overrides = overrides or {}
    def annotate(match):
        chinese = match.group()
        sounds = readings(chinese)
        # Longer known contexts take precedence over isolated characters.
        occupied = set()
        for phrase, supplied in sorted(overrides.items(), key=lambda x: -len(x[0])):
            start = chinese.find(phrase)
            while start >= 0:
                indices = set(range(start,start+len(phrase)))
                if not occupied.intersection(indices):
                    sounds[start:start+len(phrase)] = supplied
                    occupied.update(indices)
                start = chinese.find(phrase,start+1)
        return ''.join(f'<ruby class="tone{tone(s)}">{html.escape(c)}<rt>{html.escape(s)}</rt></ruby>' for c,s in zip(chinese,sounds))
    # Escape non-Chinese input before insertion; source HTML never executes.
    parts, end = [], 0
    for match in HAN.finditer(text):
        parts += [html.escape(text[end:match.start()]), annotate(match)]
        end = match.end()
    parts.append(html.escape(text[end:]))
    return ''.join(parts).replace('\n','<br>')

def entry_overrides(entry):
    result = {}
    for text, supplied in ((entry.target,entry.pinyin),(entry.source_zh,entry.source_pinyin),(entry.transfer_zh,entry.transfer_pinyin)):
        syllables = align(text,supplied)
        offset=0
        for match in HAN.finditer(text):
            result[match.group()] = syllables[offset:offset+len(match.group())]
            offset += len(match.group())
    return result
