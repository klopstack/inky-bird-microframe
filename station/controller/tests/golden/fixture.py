"""Deterministic, asymmetric 1600x1200 image that exercises dithering."""

from PIL import Image, ImageDraw


def make_image() -> Image.Image:
    red = Image.linear_gradient("L").resize((1600, 1200), Image.Resampling.NEAREST)
    green = red.transpose(Image.Transpose.ROTATE_180)
    blue = Image.radial_gradient("L").resize((1600, 1200), Image.Resampling.NEAREST)
    image = Image.merge("RGB", (red, green, blue))
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 199, 99), fill=(255, 0, 0))
    draw.rectangle((1400, 0, 1599, 99), fill=(0, 0, 255))
    draw.rectangle((0, 1100, 199, 1199), fill=(0, 255, 0))
    draw.rectangle((1400, 1100, 1599, 1199), fill=(255, 255, 0))
    draw.rectangle((700, 500, 799, 599), fill=(0, 0, 0))
    draw.rectangle((800, 600, 899, 699), fill=(255, 255, 255))
    return image
