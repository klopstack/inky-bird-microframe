"""Reading printed measurements such as '4 ft 6 in-5 ft 5 in (1.4-1.7 m)'."""
from __future__ import annotations

import re
from dataclasses import dataclass

# unit -> (system, kind, size in cm or g)
UNITS = {
    "mm": ("metric", "length", 0.1), "cm": ("metric", "length", 1.0),
    "m": ("metric", "length", 100.0), "in": ("us", "length", 2.54), "ft": ("us", "length", 30.48),
    "g": ("metric", "mass", 1.0), "kg": ("metric", "mass", 1000.0),
    "oz": ("us", "mass", 28.35), "lb": ("us", "mass", 453.6),
}
_WORDS = {
    "millimet(?:er|re)s?": "mm", "centimet(?:er|re)s?": "cm", "met(?:er|re)s?": "m",
    "inch(?:es)?": "in", "feet|foot": "ft", "kilograms?|kilos?|kgs": "kg", "grams?|gm": "g",
    "ounces?": "oz", "pounds?|lbs": "lb",
}
_FRACTIONS = {"\u00bd": "1/2", "\u00bc": "1/4", "\u00be": "3/4", "\u215b": "1/8",
              "\u215c": "3/8", "\u215d": "5/8", "\u215e": "7/8"}
_UNIT = r"(?:mm|cm|kg|in|ft|lb|oz|m|g)\b"
_SEP = r"(?:-|\u2013|\u2014|\bto\b)"
_AMOUNT = re.compile(rf"(\d+(?:\.\d+)?)(?:\s?{_SEP}\s?(\d+(?:\.\d+)?))?\s?({_UNIT})")
_BETWEEN = re.compile(rf"\s*{_SEP}?\s*")


@dataclass(frozen=True)
class Amount:
    system: str
    kind: str
    value: float  # cm or g
    slack: float  # half of the last printed digit, in the same unit


def canonical(text: str) -> str:
    """Decimal numbers, plain hyphens and short unit names, single spaces."""
    text = re.sub("[\u2010\u2011\u2212]", "-", text).replace("\u2044", "/")
    for sign, plain in _FRACTIONS.items():
        text = text.replace(sign, f" {plain}")
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    text = re.sub(r"(?:(\d+)(?:\s+|-|\+))?(\d)/(\d{1,2})\b",
                  lambda m: f"{int(m[1] or 0) + int(m[2]) / max(1, int(m[3])):g}", text)
    text = re.sub(r"(?<=\d)\s*(?:\"|\u2033|\u201d|'')", " in", text)
    text = re.sub(r"(?<=\d)\s*(?:'|\u2032|\u2019)", " ft ", text)
    for words, unit in _WORDS.items():
        text = re.sub(rf"(?i)(?<![a-z])(?:{words})\b", unit, text)
    return " ".join(text.split())


def _read(text: str) -> tuple[list[tuple[int, int, list[Amount]]], str]:
    """Amounts with their positions in canonical text, and the text left over."""
    found: list[tuple[int, int, list[Amount]]] = []
    rest, last, small = [], 0, ""
    for m in _AMOUNT.finditer(text):
        system, kind, size = UNITS[m[3]]
        amounts = [Amount(system, kind, float(n) * size,
                          0.5 * size / 10 ** len(n.partition(".")[2])) for n in m.groups()[:2] if n]
        gap = text[last:m.start()]
        if found and not gap.strip() and m[3] == small:  # 4 ft 6 in, 2 lb 3 oz
            whole = found[-1][2][-1]
            added = Amount(system, kind, whole.value + amounts[0].value, amounts[0].slack)
            found[-1] = (found[-1][0], m.end(), [*found[-1][2][:-1], added, *amounts[1:]])
            small = ""
        else:
            rest.append(gap)
            found.append((m.start(), m.end(), amounts))
            small = {"ft": "in", "lb": "oz"}.get(m[3], "")
        last = m.end()
    return found, " ".join([*rest, text[last:]])


def amounts(text: str) -> list[Amount]:
    return [a for _, _, group in _read(canonical(text))[0] for a in group]


def readable(text: str) -> bool:
    """Whether it has an amount and every number in it belongs to one."""
    found, rest = _read(canonical(text))
    return bool(found) and not re.search(r"\d", rest)


def units_agree(text: str) -> bool:
    """Whether its US and metric ranges are the same size, allowing for rounding.
    True when only one system is given."""
    every = amounts(text)
    for kind in ("length", "mass"):
        us, metric = ([a for a in every if a.kind == kind and a.system == s]
                      for s in ("us", "metric"))
        if us and metric:
            for end in (min, max):
                a, b = (end(side, key=lambda x: x.value) for side in (us, metric))
                if abs(a.value - b.value) > a.slack + b.slack + 0.1 * max(a.value, b.value):
                    return False
    return True


def tidy_range(text: str) -> str:
    """'8.3 - 9.8 in' and '8.3 to 9.8 in' as '8.3\u20139.8 in'; 'up to 9 in' stays."""
    words = "|".join([r"mm|cm|kg|in|ft|lb|oz|m|g", *_WORDS])
    return re.sub(rf"(?i)(\d(?:\s*(?:{words})\b)?)\s*"
                  "(?:[-\u2010-\u2014\u2212]|\\bto\\b)\\s*(?=\\d)(?!\\d{1,2}[/\u2044]\\d)",
                  "\\1\u2013", text)


def drop_misprints(text: str) -> str:
    """Remove measurements printed as two different sizes, like
    '6 ft 6 in-8 in (2-2.4 m)', so that nothing is copied from them."""
    out, last = [], 0
    for m in re.finditer(r"\(([^()]{2,40})\)", text):
        inside = canonical(m[1])
        found, rest = _read(inside)
        if not found or re.sub(rf"{_SEP}|\babout\b|\bapprox\b|[~.\s]", "", rest):
            continue
        # the amounts that run right up to the bracket
        start = max(last, m.start() - 60)
        words = list(re.finditer(r"\S+", text[start:m.start()]))
        begin = None
        for word in reversed(words):
            piece = canonical(text[start + word.start():m.start()])
            groups, left = _read(piece)
            if groups and not re.sub(rf"{_SEP}|\s", "", left):
                begin = start + word.start()
            elif re.search(r"[^\W\d_]{3,}|[;:,]$", word[0]) and canonical(word[0]) not in UNITS:
                break
        if begin is not None and not units_agree(f"{text[begin:m.start()]} ({m[1]})"):
            out += [text[last:begin], "[misprinted measurement]"]
            last = m.end()
    return "".join([*out, text[last:]])
