"""Turn the Gemini-generated artwork into the app icon.

assets/source/gemini-logo.jpg (1024x1024, rounded icon on a gradient margin)
  -> assets/icon.png, assets/icon.ico, devsweep/icon.png, devsweep/icon.ico

Run: python tools/icon_from_image.py   (needs Pillow)
"""
import os
import shutil

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
SRC = os.path.join(ROOT, "assets", "source", "gemini-logo.jpg")
CROP = (140, 135, 882, 877)   # the inner rounded square of the artwork
RADIUS = 0.19                  # corner radius as a share of the side


def build() -> Image.Image:
    art = Image.open(SRC).convert("RGBA").crop(CROP)
    side = 1024
    art = art.resize((side, side), Image.LANCZOS)
    scale = 4  # draw the mask big for smooth corners
    mask = Image.new("L", (side * scale, side * scale), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, side * scale - 1, side * scale - 1],
                                           radius=int(side * scale * RADIUS), fill=255)
    art.putalpha(mask.resize((side, side), Image.LANCZOS))
    return art


if __name__ == "__main__":
    icon = build()
    png = os.path.join(ROOT, "assets", "icon.png")
    ico = os.path.join(ROOT, "assets", "icon.ico")
    icon.resize((512, 512), Image.LANCZOS).save(png)
    icon.resize((256, 256), Image.LANCZOS).save(
        ico, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    for f in (png, ico):
        shutil.copy(f, os.path.join(ROOT, "devsweep", os.path.basename(f)))
    print("icon written")
