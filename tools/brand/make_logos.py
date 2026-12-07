"""Draw the Cairnport desktop logos for the 'veylorah' brand theme (Veylorah wallet colours).
Writes PNGs with the same pixel sizes as Haveno's dark-mode logos, so layouts stay as they are.
Usage: python3 make_logos.py OUT_DIR [BRAND_WORD] [TAGLINE]"""
import os
import sys

from PIL import Image, ImageDraw, ImageFont

TEAL, SILVER, MUTED = (113, 223, 209, 255), (227, 234, 241, 255), (169, 187, 203, 255)
FONT_DIR = "/usr/share/fonts/opentype/inter"
OUT = sys.argv[1]
WORD = sys.argv[2] if len(sys.argv) > 2 else "Cairnport"
TAG = sys.argv[3] if len(sys.argv) > 3 else "EXCHANGE"


def font(weight, size):
    return ImageFont.truetype(os.path.join(FONT_DIR, f"Inter-{weight}.otf"), size)


def cairn(d, x, y, h):
    """Three stacked stones, widest at the bottom; (x, y) is the bottom-left corner, h the total height."""
    stones = [(1.00, 0.36), (0.74, 0.32), (0.46, 0.30)]  # width factor, height factor of h
    w0 = h * 1.05
    gap = h * 0.03
    cy = y
    for wf, hf in stones:
        w, sh = w0 * wf, h * hf - gap
        left = x + (w0 - w) / 2
        d.rounded_rectangle([left, cy - sh, left + w, cy], radius=sh * 0.48, fill=TEAL)
        cy -= sh + gap
    return w0


def landscape(size, path, testnet=False):
    W, H = size
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    mark_h = H * 0.62
    pad = H * 0.19
    mw = cairn(d, pad, H - pad, mark_h)
    word = font("Bold", int(H * 0.40))
    tag = font("Medium", int(H * 0.15))
    tx = pad + mw + H * 0.20
    d.text((tx, H * 0.14), WORD, font=word, fill=SILVER)
    d.text((tx + H * 0.02, H * 0.64), TAG + (" · TESTNET" if testnet else ""), font=tag, fill=MUTED)
    im.save(path)


def splash(size, path, testnet=False):
    W, H = size
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    mark_h = H * 0.42
    cairn(d, (W - mark_h * 1.05) / 2, H * 0.50, mark_h)
    word = font("Bold", int(H * 0.17))
    tag = font("Medium", int(H * 0.065))
    bw = d.textlength(WORD, font=word)
    d.text(((W - bw) / 2, H * 0.55), WORD, font=word, fill=SILVER)
    t = TAG + (" · TESTNET" if testnet else "")
    d.text(((W - d.textlength(t, font=tag)) / 2, H * 0.78), t, font=tag, fill=MUTED)
    im.save(path)


os.makedirs(OUT, exist_ok=True)
landscape((2604, 772), os.path.join(OUT, "logo_landscape_dark_mode.png"))
landscape((2604, 772), os.path.join(OUT, "logo_splash_landscape_dark_mode.png"))
splash((684, 414), os.path.join(OUT, "logo_splash_dark_mode.png"))
splash((684, 480), os.path.join(OUT, "logo_splash_testnet_dark_mode.png"), testnet=True)
print("wrote", OUT)


def coin(path, px=512):
    """VEY coin icon used wherever Haveno shows the base currency's logo: teal disc, navy V."""
    im = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([0, 0, px - 1, px - 1], fill=TEAL)
    w = px * 0.11
    d.line([(px * 0.28, px * 0.30), (px * 0.50, px * 0.72), (px * 0.72, px * 0.30)], fill=(7, 19, 33, 255), width=int(w), joint="curve")
    im.save(path)


coin(os.path.join(OUT, "xmr_logo.png"))
