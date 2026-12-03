#!/usr/bin/env python3
"""Generate the left-hand ASCII art for the profile card (profile/ascii.txt).

Needs Pillow and numpy (pip install pillow numpy).

Examples:
  # the current profile art: the photo, cut out of its background, head and shoulders
  python3 scripts/photo_to_ascii.py profile/photo.png --mask profile/photo_mask.png \\
      --crop 80,6,228,135 --cols 110 --cell 0.44

  # a plain photo, no cutout
  python3 scripts/photo_to_ascii.py profile/photo.jpg --cols 60

  # from text, rendered with a bold monospace font (use \\n for a second line)
  python3 scripts/photo_to_ascii.py --text "SHAZ\\nAAN" --cols 48

Options:
  --cols N       width of the art in characters (default 60)
  --out PATH     output file (default profile/ascii.txt)
  --invert       swap light and dark (use for dark photos on a dark card)
  --crop X0,Y0,X1,Y1  crop the photo first (pixels of the original photo)
  --mask PATH    cutout mask, same size as the photo (white = person, black = background).
                 Background cells are left blank and the tones inside the person are
                 stretched and sharpened so hair, brows, eyes and beard stay readable.
  --cell R       character width / height (default 0.5; the card's art uses 0.44)

The card draws the art in a smaller font than the text next to it (see ART_* in
render_profile.py), so a larger --cols gives a sharper face.
"""
import argparse
import pathlib
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = pathlib.Path(__file__).resolve().parent.parent
# Dark -> light. Denser glyphs are drawn for brighter pixels.
RAMP = " .:-=+*#%@"
# Character cells are roughly twice as tall as they are wide.
CELL_ASPECT = 0.5

# Tone mapping for cutout portraits (--mask). Gamma > 1 pushes skin down into the
# middle of the ramp so nose, lips and cheeks keep some shading.
TONE_GAMMA = 1.3
SHARPEN_RADIUS = 5
SHARPEN_AMOUNT = 0.5

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf",
    "/System/Library/Fonts/Menlo.ttc",
    "C:/Windows/Fonts/consolab.ttf",
]


def load_font(size):
    for path in FONT_CANDIDATES:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    # Pillow >= 10.1 can scale its built-in font.
    return ImageFont.load_default(size=size)


def render_text(text, size=72):
    """Return a white-on-black image of the text, cropped to its bounding box."""
    font = load_font(size)
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    left, top, right, bottom = (
        round(v) for v in probe.multiline_textbbox((0, 0), text, font=font, align="center")
    )
    pad = size // 4
    img = Image.new("L", (right - left + 2 * pad, bottom - top + 2 * pad), 0)
    ImageDraw.Draw(img).multiline_text(
        (pad - left, pad - top), text, font=font, fill=255, align="center", spacing=size // 24
    )
    return img


def trim(lines):
    """Drop fully blank rows at the top and bottom so the card stays tight."""
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    return lines


def subject_to_ascii(img, mask, cols, cell=CELL_ASPECT, invert=False, upscale=3):
    """ASCII art of the masked person only; everything outside the mask stays blank."""
    size = (img.width * upscale, img.height * upscale)
    gray = np.asarray(img.convert("L").resize(size, Image.LANCZOS), dtype=float)
    cover = np.asarray(mask.convert("L").resize(size, Image.LANCZOS), dtype=float) / 255

    # Stretch tones using the person's pixels only, then sharpen so features pop.
    person = gray[cover > 0.5]
    lo, hi = np.percentile(person, 1), np.percentile(person, 99.5)
    tone = np.clip((gray - lo) / (hi - lo), 0, 1)
    blurred = np.asarray(
        Image.fromarray((tone * 255).astype("uint8")).filter(ImageFilter.GaussianBlur(SHARPEN_RADIUS)), dtype=float
    ) / 255
    tone = np.clip(tone + SHARPEN_AMOUNT * (tone - blurred), 0, 1) ** TONE_GAMMA
    if invert:
        tone = 1 - tone

    rows = max(1, round(size[1] / size[0] * cols * cell))
    def cells(a):
        return np.asarray(Image.fromarray((a * 255).astype("uint8")).resize((cols, rows), Image.BOX), dtype=float) / 255
    tone, cover = cells(tone), cells(cover)

    # Index 0 (blank) is kept for the background, and the person never drops below
    # ":" so dark hair and beard keep a visible silhouette on a dark card.
    floor = 2
    levels = len(RAMP) - 1 - floor
    lines = []
    for y in range(rows):
        row = "".join(
            " " if cover[y, x] < 0.45 else RAMP[floor + round(tone[y, x] * levels)] for x in range(cols)
        )
        lines.append(row.rstrip())
    return "\n".join(trim(lines)) + "\n"


def to_ascii(img, cols, invert=False, cell=CELL_ASPECT):
    gray = img.convert("L")
    w, h = gray.size
    rows = max(1, round(h / w * cols * cell))
    gray = gray.resize((cols, rows), Image.LANCZOS)
    pixels = gray.load()
    levels = len(RAMP) - 1
    lines = []
    for y in range(rows):
        row = []
        for x in range(cols):
            value = pixels[x, y]
            if invert:
                value = 255 - value
            row.append(RAMP[round(value / 255 * levels)])
        lines.append("".join(row).rstrip())
    return "\n".join(trim(lines)) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("image", nargs="?", help="image file to convert")
    parser.add_argument("--text", help="render this text instead of an image")
    parser.add_argument("--cols", type=int, default=60)
    parser.add_argument("--out", default=str(ROOT / "profile" / "ascii.txt"))
    parser.add_argument("--invert", action="store_true")
    parser.add_argument("--crop", help="X0,Y0,X1,Y1 box to crop from the photo")
    parser.add_argument("--mask", help="cutout mask image (white = person)")
    parser.add_argument("--cell", type=float, default=CELL_ASPECT, help="character width / height")
    args = parser.parse_args()

    if bool(args.image) == bool(args.text):
        parser.error("give either an image path or --text, not both or neither")

    img = render_text(args.text) if args.text else Image.open(args.image)
    mask = Image.open(args.mask) if args.mask else None
    if mask is not None and mask.size != img.size:
        parser.error(f"mask is {mask.size} but the photo is {img.size}; they must match")
    if args.crop:
        box = tuple(int(v) for v in args.crop.split(","))
        img = img.crop(box)
        mask = mask.crop(box) if mask is not None else None

    if mask is not None:
        art = subject_to_ascii(img, mask, args.cols, args.cell, args.invert)
    else:
        art = to_ascii(img, args.cols, args.invert, args.cell)

    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(art, encoding="utf-8")
    print(f"wrote {out} ({art.count(chr(10))} lines)", file=sys.stderr)


if __name__ == "__main__":
    main()
