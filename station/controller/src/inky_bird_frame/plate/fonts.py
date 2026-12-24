"""Style-scoped font factory (Pen) and the shared word-wrapper."""
from __future__ import annotations

from PIL import ImageDraw, ImageFont

_font_cache: dict[tuple, ImageFont.FreeTypeFont] = {}


class Pen:
    """Style-scoped font factory; caches FreeType handles per
    (path, size, kind). Variable fonts get an explicit axis weight.
    `scale` shrinks sizes/lead/gap uniformly (auto-fit, see
    text_panels.fit_pen) — rounded so caches stay finite."""

    def __init__(self, sc: dict, scale: float = 1.0) -> None:
        self.sc = sc
        self.scales = scale
        self.sizes = {k: max(8, int(round(v * scale))) for k, v in
                      sc["sizes"].items()}
        self.lead = sc["lead"] * scale
        self.gap = sc["gap"] * scale

    def f(self, kind: str, key: str) -> ImageFont.FreeTypeFont:
        k = (str(self.sc["paths"][kind]), self.sizes[key], kind)
        if k in _font_cache:
            return _font_cache[k]
        ft = ImageFont.truetype(str(self.sc["paths"][kind]), self.sizes[key])
        if self.sc.get("var"):
            ft.set_variation_by_axes([700 if kind == "bold" else 400])
        _font_cache[k] = ft
        return ft


def wrap(d: ImageDraw.ImageDraw, text: str, ft: ImageFont.FreeTypeFont,
         max_width: float) -> list[str]:
    """Greedy word-wrap to a pixel width. Pure function of (d, ft)."""
    words, lines, cur = text.split(), [], ""
    for word in words:
        trial = f"{cur} {word}".strip()
        if d.textlength(trial, font=ft) <= max_width:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines
