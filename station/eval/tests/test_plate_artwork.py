import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from plate.artwork import cutout  # noqa: E402

SHEET = Image.new("RGB", (400, 540), (243, 232, 219))


def painting():
    img = Image.new("RGB", (400, 540), (252, 248, 240))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, 399, 3), fill=(240, 230, 214))       # darker painted edge
    d.ellipse((130, 150, 270, 350), fill=(90, 70, 50))      # bird
    d.ellipse((165, 200, 235, 300), fill=(252, 248, 240))   # its white belly
    d.rectangle((40, 440, 160, 500), fill=(212, 204, 192))  # paper shading
    return img


def test_cutout_keeps_the_bird_and_drops_paper_shading():
    a = cutout(painting(), SHEET).split()[3]
    assert a.getpixel((150, 250)) == 255
    assert a.getpixel((200, 250)) == 255  # belly is filled in, not see-through
    assert a.getpixel((100, 470)) == 0
    assert a.getpixel((330, 250)) == 0


def test_cutout_matches_the_paper_colour():
    assert cutout(painting(), SHEET).convert("RGB").getpixel((330, 250)) == (243, 232, 219)


def white_bird():
    img = Image.new("RGB", (880, 1184), (252, 248, 240))
    d = ImageDraw.Draw(img)
    d.ellipse((250, 300, 650, 700), outline=(226, 222, 214), width=4)
    d.rectangle((420, 330, 470, 380), fill=(10, 10, 10))
    return img


def test_white_bird_is_opaque_and_whiter_than_the_page():
    from plate.artwork import pale_share
    assert pale_share(white_bird()) > 0.4 > pale_share(painting().resize((880, 1188)))
    fig = cutout(white_bird(), SHEET, support={"y": 507, "left": 300, "right": 700})
    r, g, b, a = fig.getpixel((450, 500))
    assert a == 255 and min(r, g, b) > 240
    assert fig.getpixel((100, 500))[3] == 0
    assert fig.getpixel((450, 650))[3] < 255 or min(fig.getpixel((450, 650))[:3]) < 225


def test_figure_is_kept_off_the_scale():
    from plate.artwork import clear_of_scale
    from plate.constants import H, W
    from plate.vision_layout import SCALE_RECT
    for box in ((400, 700, 1550, 1600), (30, 700, 1700, 1600), (400, 700, 1300, 1600)):
        fig = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(fig).rectangle(box, fill=(90, 70, 50, 255))
        left, _, right, bottom = clear_of_scale(fig).split()[3].getbbox()
        assert left > 0 and right <= SCALE_RECT[0] and abs(bottom - 1601) <= 1
        if box[2] == 1300:
            assert (left, right) == (400, 1301)


def test_pale_wash_does_not_reach_the_scale():
    from plate.artwork import clear_of_scale
    from plate.constants import H, W
    from plate.vision_layout import SCALE_RECT
    for alpha in (20, 125):
        fig = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(fig)
        d.rectangle((400, 700, 1750, 1600), fill=(90, 70, 50, alpha))
        d.rectangle((400, 700, 1000, 1500), fill=(90, 70, 50, 255))
        assert clear_of_scale(fig).split()[3].getbbox()[2] <= SCALE_RECT[0]


def test_paper_grain_and_shading_are_not_taken_for_a_white_bird():
    import random

    from plate.artwork import pale_share
    img = painting().resize((880, 1188))
    rnd = random.Random(1)
    grain = Image.new("L", img.size)
    grain.putdata([rnd.choice((0, 2, 4)) for _ in range(img.width * img.height)])
    img = Image.composite(Image.new("RGB", img.size, (0, 0, 0)), img, grain)
    assert pale_share(img) < 0.4
    alpha = cutout(img, SHEET).split()[3]
    assert sum(alpha.histogram()[128:]) < 0.3 * img.width * img.height
