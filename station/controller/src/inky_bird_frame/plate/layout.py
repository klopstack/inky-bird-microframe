"""River — scanline free-interval text layout around dark-ink occupancy.

'A flow around the bill' core (direction 1 of the flow brainstorm,
2026-10-06). Occupancy is a thresholded, dilation-dilated darkness map at
half resolution; a text line may only occupy a CONTINUOUS free run, so
paragraphs wrap around illustration intrusions instead of overlapping.

wave-6 additions (2026-10-07): the constructor optionally UNIONs the
hero's exact cutout alpha with the luminance threshold (washed mid-tones
fool the <150 test, the cutout ramp does not), and corridor_capacity()
reports MEASURED span capacity so flow budgets stop being the static box
width (the wave-5 blow-up root)."""
from __future__ import annotations

from PIL import Image, ImageChops, ImageFilter


class River:
    def __init__(self, img: Image.Image, margin: int = 8,
                 lead: float = 54,
                 hero_alpha: Image.Image | None = None) -> None:
        self.scale = 2
        self.lead_ref = lead
        lum = img.convert("L")
        self.lum_soft = lum.filter(ImageFilter.GaussianBlur(30))
        dark = lum.point(lambda v: 255 if v < 150 else 0)
        # wave-6 (revised wave-6.5, 2026-10-09): seed the river with the
        # hero's SOLID figure via the cutout alpha — but only where it is
        # truly opaque. The original >8 union admitted the faint repaint
        # WASH the model lays over the sheet: measured 6.5% of the
        # "clean" left column carried alpha 9-160, and 100% of those
        # pixels sit on BRIGHT paper (luma>195). They are paintable
        # ground (the feathered line backing repaints them per line;
        # cream inversion is gated separately by lum_soft) — treating
        # them as occupied fragmented the corridor until no ~370px line
        # could be placed in the top two thirds of a visually spotless
        # column. Solid figure (body, branches, studies) sits at
        # alpha>=160 (plate fraction ~5.8%, tightly the figure's
        # footprint); faint wash does not. Washed MID-TONES (the
        # original motivation, lum 150-195 over solid feather) still
        # register: they ride the solid-alpha rim.
        if hero_alpha is not None:
            a = hero_alpha.convert("L").resize(img.size, Image.BILINEAR)
            a = a.point(lambda v: 255 if v > 160 else 0)
            dark = ImageChops.lighter(dark, a)
        k = 2 * margin + 1
        # MORPHOLOGICAL OPENING, then DILATION: the <150 test on a
        # scanned sheet keeps paper-mottle specks (master S's grain has
        # a luma tail into <150); each would, once dilated, poison an
        # 18px-wide corridor column. Two 3x3 erosions kill specks
        # <= ~5px while strokes, branches and bodies survive (then
        # re-dilated by k: net outward gain — thin lines fatten, never
        # thin). MaxFilter/MinFilter commute with the lighter()-union,
        # so unioning first is pixel-identical to per-source morphology.
        for _ in range(2):
            dark = dark.filter(ImageFilter.MinFilter(3))
        dark = dark.filter(ImageFilter.MaxFilter(k))
        s = 1 // self.scale
        self.mask = dark.resize((img.width // 2, img.height // 2), Image.BILINEAR)
        self.mask = self.mask.point(lambda v: 255 if v > 40 else 0)
        self.mp = self.mask.load()
        self.w, self.h = self.mask.size

    def avail(self, y: float, x_min: float, x_max: float) -> float:
        """Width (full-res px) of the widest free run intersecting
        [x_min, x_max] across the ~one-line band starting at y."""
        ys0 = max(0, int(y // self.scale))
        ys1 = min(self.h, int((y + self.lead_ref) // self.scale))
        xs0 = max(0, int(x_min // self.scale))
        xs1 = min(self.w, int(x_max // self.scale))  # exclusive bound
        best = run = 0
        for xs in range(xs0, xs1):
            occ = any(self.mp[xs, ys] for ys in range(ys0, ys1))
            run = 0 if occ else run + 1
            if run > best:
                best = run
        return best * self.scale

    def place(self, y: float, x_min: float, x_max: float,
              need_w: float) -> float | None:
        """Left x for a line of width need_w within [x_min, x_max], or
        None if no free run is wide enough in the band."""
        ys0 = max(0, int(y // self.scale))
        ys1 = min(self.h, int((y + self.lead_ref) // self.scale))
        xs0 = max(0, int(x_min // self.scale))
        xs1 = min(self.w - 1, int(x_max // self.scale))  # inclusive bound
        need = int(need_w // self.scale)
        run = 0
        for xs in range(xs0, xs1 + 1):
            occ = any(self.mp[xs, ys] for ys in range(ys0, ys1))
            if occ:
                run = 0
                continue
            run += 1
            if run >= need:
                start = max((xs - run + 1) * self.scale, x_min)
                if xs1 * self.scale - start >= need_w:
                    return start
        return None

    def dark(self, box) -> bool:
        """True if the backdrop under box is too dark for dark ink."""
        crop = self.lum_soft.crop(tuple(int(v) for v in box)).resize((1, 1))
        return crop.getpixel((0, 0)) < 168

    def occupy_rect(self, box) -> None:
        """Force a zone occupied (used for pasted studies in flow mode)."""
        from PIL import ImageDraw
        d = ImageDraw.Draw(self.mask)
        d.rectangle([int(box[0] // self.scale), int(box[1] // self.scale),
                     int(box[2] // self.scale), int(box[3] // self.scale)],
                    fill=255)
        self.mp = self.mask.load()


def build_river(img: Image.Image, lead: float = 54,
                hero_alpha: Image.Image | None = None) -> River:
    r = River(img, hero_alpha=hero_alpha)
    r.lead_ref = lead
    return r


def corridor_samples(r: River, x0: float, x1: float, y0: float,
                     y1: float, lead: float) -> list[float]:
    """Free-run widths (px) sampled one line apart (every `lead` px) down
    [y0, y1], top to bottom."""
    vals: list[float] = []
    saved = r.lead_ref
    r.lead_ref = lead
    try:
        y = y0
        while y < y1:
            vals.append(r.avail(y, x0, x1))
            y += lead
    finally:
        r.lead_ref = saved
    return vals


def corridor_capacity(r: River, x0: float, x1: float, y0: float,
                      y1: float, lead: float) -> float:
    """Conservative corridor width for budgeting: the 10th percentile of
    free-run widths sampled one line apart (every `lead` px) down
    [y0, y1]. Flow mode drives fit/prepare from THIS instead of the static
    box width — wave-5's blow-up was a pen sized for the widest plausible
    line meeting a corridor that narrows mid-span (around the body and
    tail), then wrap exploding past the zone floor."""
    vals = corridor_samples(r, x0, x1, y0, y1, lead)
    if not vals:
        return max(0.0, x1 - x0)
    vals.sort()
    return vals[max(0, len(vals) // 10)]
