# -*- coding: utf-8 -*-
"""Generate the app icon (app.png / app.ico) for Wallpaper 转换器."""
from pathlib import Path
import math
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
ASSETS.mkdir(parents=True, exist_ok=True)

S = 1024
SS = 2  # extra supersampling for crisp vector shapes
W = S * SS

# ---------- gradient rounded square ----------
yy, xx = np.mgrid[0:W, 0:W].astype(np.float32)
t = ((xx + yy) / (2.0 * (W - 1))).clip(0, 1)
c0 = np.array([34, 211, 238], dtype=np.float32)    # cyan
c1 = np.array([96, 120, 255], dtype=np.float32)    # indigo
c2 = np.array([190, 105, 255], dtype=np.float32)   # violet
mb = np.clip(t / 0.55, 0, 1)[..., None]
me = np.clip((t - 0.55) / 0.45, 0, 1)[..., None]
rgb = (c0 * (1 - mb) + c1 * mb) * (1 - me) + c2 * me
arr = np.zeros((W, W, 4), dtype=np.uint8)
arr[..., :3] = rgb.astype(np.uint8)
arr[..., 3] = 255
base = Image.fromarray(arr, "RGBA")

mask = Image.new("L", (W, W), 0)
ImageDraw.Draw(mask).rounded_rectangle([0, 0, W - 1, W - 1], radius=int(236 * SS), fill=255)
img = Image.new("RGBA", (W, W), (0, 0, 0, 0))
img.paste(base, (0, 0), mask)

# soft glossy highlight in the top-left
glow = Image.new("RGBA", (W, W), (0, 0, 0, 0))
gd = ImageDraw.Draw(glow)
gd.ellipse([-int(0.35 * W), -int(0.55 * W), int(0.72 * W), int(0.30 * W)], fill=(255, 255, 255, 62))
glow = glow.filter(ImageFilter.GaussianBlur(int(0.06 * W)))
img.alpha_composite(Image.composite(glow, Image.new("RGBA", (W, W), (0, 0, 0, 0)), mask))

# subtle inner rim
rim = Image.new("RGBA", (W, W), (0, 0, 0, 0))
rd = ImageDraw.Draw(rim)
rd.rounded_rectangle([10 * SS, 10 * SS, W - 10 * SS, W - 10 * SS], radius=int(226 * SS), outline=(255, 255, 255, 58), width=6 * SS)
img.alpha_composite(rim)


def P(x, y):
    """1024-design coordinates -> working coordinates."""
    return (int(x * SS), int(y * SS))


def ellipse(draw, box, fill):
    draw.ellipse([P(box[0], box[1]), P(box[2], box[3])], fill=fill)


# ---------- shadow layer for main glyphs ----------
shadow = Image.new("RGBA", (W, W), (0, 0, 0, 0))
sd = ImageDraw.Draw(shadow)
# play triangle shadow
tri = [(318, 262), (318, 738), (690, 500)]
sd.polygon([P(x, y + 16) for x, y in tri], fill=(15, 23, 60, 95))
# note badge shadow
ellipse(sd, (596, 616, 976, 996), (15, 23, 60, 100))
shadow = shadow.filter(ImageFilter.GaussianBlur(18 * SS))
img.alpha_composite(shadow)

d = ImageDraw.Draw(img)

# ---------- white play triangle (rounded corners) ----------
tri = [(336, 258), (336, 742), (716, 500)]
d.polygon([P(x, y) for x, y in tri], fill=(255, 255, 255, 255))
# round the corners by stroking the outline and filling the joints
pts = [P(x, y) for x, y in tri]
d.line(pts + [pts[0]], fill=(255, 255, 255, 255), width=44 * SS, joint="curve")
for px, py in pts:
    r = 22 * SS
    d.ellipse([px - r, py - r, px + r, py + r], fill=(255, 255, 255, 255))

# ---------- music-note badge ----------
badge = (612, 632, 972, 992)
ellipse(d, badge, (24, 22, 82, 255))
# badge ring
d.arc([P(628, 648), P(956, 976)], start=200, end=340, fill=(116, 132, 245, 255), width=8 * SS)

# beamed eighth notes, white
white = (255, 255, 255, 255)
# heads (slightly tilted ellipses via rotating a small layer)
heads = Image.new("RGBA", (W, W), (0, 0, 0, 0))
hd = ImageDraw.Draw(heads)
hd.ellipse([P(668, 862), P(760, 920)], fill=white)
hd.ellipse([P(808, 834), P(900, 892)], fill=white)
heads = heads.rotate(-14, resample=Image.BICUBIC, center=P(790, 865))
img.alpha_composite(heads)
d = ImageDraw.Draw(img)
# stems
d.rounded_rectangle([P(734, 664), P(756, 900)], radius=8 * SS, fill=white)
d.rounded_rectangle([P(874, 636), P(896, 872)], radius=8 * SS, fill=white)
# beam
d.polygon([P(734, 664), P(896, 624), P(896, 688), P(734, 728)], fill=white)
d.rounded_rectangle([P(734, 664), P(896, 692)], radius=7 * SS, fill=white)

# subtle accent dots (top-right)
ellipse(d, (818, 178, 854, 214), (225, 248, 255, 255))
ellipse(d, (868, 240, 890, 262), (205, 234, 255, 255))

# ---------- downsample to target sizes ----------
final = img.resize((S, S), Image.LANCZOS)
final.save(ASSETS / "app.png")
ico_sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
final.save(ASSETS / "app.ico", format="ICO", sizes=ico_sizes)
print("icon written:", ASSETS / "app.png", ASSETS / "app.ico")
