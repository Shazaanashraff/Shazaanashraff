#!/usr/bin/env python3
"""Generate the left-hand ASCII art for the profile card (profile/ascii.txt).

Needs Pillow (pip install pillow).

Examples:
  # from a photo (save it inside the repo first, e.g. profile/photo.jpg)
  python3 scripts/photo_to_ascii.py profile/photo.jpg --cols 60

  # from text, rendered with a bold monospace font (use \\n for a second line)
  python3 scripts/photo_to_ascii.py --text "SHAZ\\nAAN" --cols 48

Options:
  --cols N       width of the art in characters (default 60)
  --out PATH     output file (default profile/ascii.txt)
  --invert       swap light and dark (use for dark photos on a dark card)
"""
import argparse
import pathlib
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(__file__).resolve().parent.parent
# Dark -> light. Denser glyphs are drawn for brighter pixels.
RAMP = " .:-=+*#%@"
# Character cells are roughly twice as tall as they are wide.
CELL_ASPECT = 0.5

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


def to_ascii(img, cols, invert=False):
    gray = img.convert("L")
    w, h = gray.size
    rows = max(1, round(h / w * cols * CELL_ASPECT))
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
    # Drop fully blank rows at the top and bottom so the card stays tight.
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("image", nargs="?", help="image file to convert")
    parser.add_argument("--text", help="render this text instead of an image")
    parser.add_argument("--cols", type=int, default=60)
    parser.add_argument("--out", default=str(ROOT / "profile" / "ascii.txt"))
    parser.add_argument("--invert", action="store_true")
    args = parser.parse_args()

    if bool(args.image) == bool(args.text):
        parser.error("give either an image path or --text, not both or neither")

    img = render_text(args.text) if args.text else Image.open(args.image)
    art = to_ascii(img, args.cols, args.invert)

    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(art, encoding="utf-8")
    print(f"wrote {out} ({art.count(chr(10))} lines)", file=sys.stderr)


if __name__ == "__main__":
    main()
