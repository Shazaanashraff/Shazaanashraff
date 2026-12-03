#!/usr/bin/env python3
"""Render profile/card.svg, the neofetch-style card at the top of the profile README.

Inputs:
  profile/info.json   the text on the right (sections and key/value rows)
  profile/ascii.txt   the art on the left (see scripts/photo_to_ascii.py)

Stats: if GITHUB_TOKEN (or GH_TOKEN) is set, repo count, stars, followers and
account age are fetched live from the GitHub REST API. Otherwise the values in
info.json's "stats" block are used. Rows whose placeholders have no value are
skipped, so a missing value never prints "{uptime}".

Only the Python standard library is needed.
"""
import calendar
import datetime as dt
import html
import json
import os
import pathlib
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
PROFILE = ROOT / "profile"

# Layout, in pixels. CHAR_W matches a 14px monospace font (about 0.6em per glyph).
FONT_SIZE = 14
CHAR_W = 8.4
LINE_H = 19
PAD_X = 22
PAD_Y = 20
# The art uses a smaller font than the text so it can be drawn with many more
# characters (a recognisable face needs ~100 columns). 0.6em per glyph; the
# cell aspect (width / height) must match --cell in scripts/photo_to_ascii.py.
ART_FONT_SIZE = 9
ART_CHAR_W = 5.4
ART_LINE_H = 12.27    # 5.4 / 12.27 = 0.44
# Denser glyphs are drawn brighter too, which gives the art more tonal range
# than ten glyphs alone. Keep in step with RAMP in scripts/photo_to_ascii.py.
ART_RAMP = " .:-=+*#%@"
ART_SHADES = ["#161b22", "#4b535d", "#6b7480", "#7b8591", "#8d97a3", "#a0a9b4", "#b4bcc6", "#cbd2da", "#e3e8ee", "#ffffff"]
GAP_PX = 34           # blank space between the art and the info, in pixels
KEY_W = 24            # width of "Key:" plus its dot leader, in characters
RULE_W = 56           # width of "- Section ----" header lines, in characters

FONT_STACK = "ui-monospace, SFMono-Regular, Consolas, 'DejaVu Sans Mono', 'Liberation Mono', monospace"

THEME = {
    "bg": "#0d1117",
    "border": "#30363d",
    "art": "#c9d1d9",
    "title": "#ffffff",
    "at": "#8b949e",
    "key": "#79c0ff",
    "value": "#e6edf3",
    "dots": "#484f58",
    "section": "#d2a8ff",
    "rule": "#30363d",
}

Segment = tuple  # (text, color_name) or (text, color_name, "bold")


# ---------- data ----------

def github_get(path, token):
    req = urllib.request.Request(
        "https://api.github.com" + path,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "User-Agent": "profile-card-renderer",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.load(resp)


def live_stats(login, token):
    user = github_get(f"/users/{login}", token)
    stars = 0
    page = 1
    while True:
        repos = github_get(f"/users/{login}/repos?per_page=100&type=owner&page={page}", token)
        stars += sum(r.get("stargazers_count", 0) for r in repos)
        if len(repos) < 100:
            break
        page += 1
    return {
        "repos": user["public_repos"],
        "followers": user["followers"],
        "stars": stars,
        "account_created": user["created_at"][:10],
    }


def format_age(created, today):
    """'3 years, 2 months, 5 days' between two dates."""
    months_total = (today.year - created.year) * 12 + (today.month - created.month)
    if today.day < created.day:
        months_total -= 1
    years, months = divmod(months_total, 12)
    m_index = created.month - 1 + months_total
    anchor_year, anchor_month = created.year + m_index // 12, m_index % 12 + 1
    anchor_day = min(created.day, calendar.monthrange(anchor_year, anchor_month)[1])
    days = (today - dt.date(anchor_year, anchor_month, anchor_day)).days

    def plural(n, word):
        return f"{n} {word}{'' if n == 1 else 's'}"

    parts = [plural(years, "year"), plural(months, "month"), plural(days, "day")]
    return ", ".join(parts)


def load_stats(info):
    stats = dict(info.get("stats", {}))
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    login = info["handle"]
    if token:
        try:
            stats.update(live_stats(login, token))
        except Exception as exc:  # network or API failure: fall back to info.json
            print(f"warning: live stats unavailable, using info.json ({exc})", file=sys.stderr)
    else:
        print("note: no GITHUB_TOKEN set, using stats from info.json", file=sys.stderr)

    created = stats.get("account_created")
    if created:
        stats["uptime"] = format_age(dt.date.fromisoformat(created), dt.date.today())
    return stats


# ---------- text layout ----------

def rule_line(name):
    head = f"- {name} "
    return [(head, "section", "bold"), ("-" * max(3, RULE_W - len(head)), "rule")]


def kv_line(key, value):
    label = f"{key}:"
    dots = "." * max(2, KEY_W - len(label))
    return [
        (" ", "value"),
        (label, "key"),
        (" ", "value"),
        (dots, "dots"),
        (" ", "value"),
        (value, "value"),
    ]


def build_info_lines(info, stats):
    lines = [
        [(info["title"]["name"], "title", "bold"), ("@", "at"), (info["title"]["host"], "title", "bold")],
        [("-" * (len(info["title"]["name"]) + len(info["title"]["host"]) + 1), "rule")],
    ]
    for section in info["sections"]:
        rows = []
        for row in section["rows"]:
            try:
                value = row["value"].format_map(stats)
            except (KeyError, ValueError):
                continue  # placeholder without data: leave the row out
            rows.append(kv_line(row["key"], value))
        if not rows:
            continue
        lines.append([("", "value")])
        lines.append(rule_line(section["name"]))
        lines.extend(rows)
    return lines


def line_width(segments):
    return sum(len(text) for text, *_ in segments)


# ---------- svg ----------

def segment_svg(text, color, weight=None):
    attrs = f' fill="{THEME[color]}"'
    if weight:
        attrs += ' font-weight="bold"'
    return f"<tspan{attrs}>{html.escape(text, quote=False)}</tspan>"


def shade_art_line(line):
    """One <tspan> per run of glyphs that share a shade.

    Every run gets an explicit x and textLength, so the art keeps its proportions
    whatever monospace font the viewer falls back to (Consolas, Menlo, DejaVu...
    all have different glyph widths).
    """
    runs = []  # [shade, first column, text]
    for col, ch in enumerate(line):
        if ch == " ":
            continue
        shade = ART_SHADES[ART_RAMP.index(ch)] if ch in ART_RAMP else ART_SHADES[-1]
        if runs and runs[-1][0] == shade and runs[-1][1] + len(runs[-1][2]) == col:
            runs[-1][2] += ch
        else:
            runs.append([shade, col, ch])
    return "".join(
        f'<tspan x="{round(PAD_X + col * ART_CHAR_W, 2)}" fill="{shade}" '
        f'textLength="{round(len(text) * ART_CHAR_W, 2)}" lengthAdjust="spacing">'
        f'{html.escape(text, quote=False)}</tspan>'
        for shade, col, text in runs
    )


def render_svg(art_lines, info_lines):
    art_cols = max((len(l) for l in art_lines), default=0)
    info_cols = max((line_width(l) for l in info_lines), default=0)
    art_w = art_cols * ART_CHAR_W
    art_h = len(art_lines) * ART_LINE_H
    info_h = len(info_lines) * LINE_H
    body_h = max(art_h, info_h)

    width = round(PAD_X * 2 + art_w + GAP_PX + info_cols * CHAR_W)
    height = round(PAD_Y * 2 + body_h + 6)
    info_x = round(PAD_X + art_w + GAP_PX)
    # Centre whichever column is shorter against the taller one.
    art_top = PAD_Y + (body_h - art_h) / 2
    info_top = PAD_Y + (body_h - info_h) / 2

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="profile card">',
        f'<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="10" '
        f'fill="{THEME["bg"]}" stroke="{THEME["border"]}"/>',
        f'<g font-family="{html.escape(FONT_STACK)}" font-size="{FONT_SIZE}" '
        f'xml:space="preserve" dominant-baseline="alphabetic">',
    ]

    out.append(f'<g font-size="{ART_FONT_SIZE}" xml:space="preserve">')
    for i, line in enumerate(art_lines):
        if line.strip():
            y = round(art_top + (i + 1) * ART_LINE_H, 1)
            out.append(f'<text y="{y}">{shade_art_line(line)}</text>')
    out.append("</g>")

    for i, segments in enumerate(info_lines):
        if not any(seg[0] for seg in segments):
            continue
        y = round(info_top + (i + 1) * LINE_H)
        spans = "".join(segment_svg(seg[0], seg[1], seg[2] if len(seg) > 2 else None) for seg in segments)
        out.append(f'<text x="{info_x}" y="{y}">{spans}</text>')

    out.append("</g>")
    out.append("</svg>")
    return "\n".join(out) + "\n"


def main():
    info = json.loads((PROFILE / "info.json").read_text(encoding="utf-8"))
    art_lines = (PROFILE / "ascii.txt").read_text(encoding="utf-8").rstrip("\n").split("\n")
    art_w = max(len(l) for l in art_lines)
    art_lines = [l.ljust(art_w) for l in art_lines]

    stats = load_stats(info)
    info_lines = build_info_lines(info, stats)

    svg = render_svg(art_lines, info_lines)
    out = PROFILE / "card.svg"
    out.write_text(svg, encoding="utf-8")
    print(f"wrote {out.relative_to(ROOT)}", file=sys.stderr)


if __name__ == "__main__":
    main()
