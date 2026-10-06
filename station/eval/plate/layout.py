"""River — scanline free-interval text layout around dark-ink occupancy.

'A flow around the bill' core (direction 1 of the flow brainstorm,
2026-10-06). Occupancy is a thresholded, dilation-dilated darkness map at
half resolution; a text line may only occupy a CONTINUOUS free run, so
paragraphs wrap around illustration intrusions instead of overlapping."""
from __future__ import annotations

from PIL import Image, ImageFilter


class River:
    def __init__(self, img: Image.Image, margin: int = 8,
                 lead: float = 54) -> None:
        self.scale = 2
        self.lead_ref = lead
        lum = img.convert("L")
        self.lum_soft = lum.filter(ImageFilter.GaussianBlur(30))
        dark = lum.point(lambda v: 255 if v < 150 else 0)
        k = 2 * margin + 1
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


def build_river(img: Image.Image, lead: float = 54) -> River:
    r = River(img)
    r.lead_ref = lead
    return r
