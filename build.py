#!/usr/bin/env python3
"""Build a red "contribution squares" GitHub profile README.

Usage:
  python build.py --photo me.jpg      # turn your photo into the square face (needs Pillow), then build all
  python build.py                     # rebuild everything from profile.json + live GitHub stats
  python build.py --demo              # fake stats, for a local preview without a username

Stats come from the GitHub API. The contribution calendar and commit/PR/issue counts
need a token: GITHUB_TOKEN or GH_TOKEN (set for you inside GitHub Actions), else `gh auth token`.
"""
import argparse
import datetime as dt
import hashlib
import json
import math
import os
import random
import subprocess
import urllib.request
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
FACE_CACHE = ASSETS / "face-grid.json"

W = 840                                   # GitHub README column is ~830 px wide
# Color themes. Each ramp has 6 levels: in dark mode level 6 is the brightest,
# in light mode level 6 is the darkest (more activity = stronger color, like GitHub).
MODES = {
    "dark": {"BG": "#0d1117", "LINE": "#21262d", "DIM": "#161b22", "TEXT": "#e6edf3", "SOFT": "#c9d1d9", "MUTED": "#7d8590"},
    "light": {"BG": "#ffffff", "LINE": "#d0d7de", "DIM": "#ebedf0", "TEXT": "#1f2328", "SOFT": "#3d444d", "MUTED": "#59636e"},
}
ACCENTS = {
    "red": {"dark": ["#2b0c10", "#4d0f15", "#7d121a", "#b5161f", "#e6212c", "#ff5560"],
            "light": ["#ffd6d8", "#ffadb1", "#ff6b73", "#e5202b", "#b0121c", "#730a10"]},
    "green": {"dark": ["#0b2614", "#0e4429", "#006d32", "#26a641", "#39d353", "#7ee787"],
              "light": ["#d2f4d9", "#9be9a8", "#40c463", "#30a14e", "#216e39", "#0f4a24"]},
    "amber": {"dark": ["#2e1a05", "#4d2c06", "#7a4508", "#b86b0b", "#f0961a", "#ffbe5c"],
              "light": ["#fde8c8", "#fbc879", "#f59e2b", "#d97706", "#a85604", "#6e3803"]},
    "blue": {"dark": ["#0a1f33", "#0c3358", "#0f4f8a", "#1a74c9", "#3b9bff", "#86c5ff"],
             "light": ["#d6e9ff", "#9ccbff", "#54a3ff", "#1f75e0", "#0f52a8", "#0a356e"]},
    "violet": {"dark": ["#1d1033", "#2e1657", "#4a2189", "#6f34c4", "#9a5cff", "#c6a2ff"],
               "light": ["#ebe2ff", "#c9b3ff", "#a07aff", "#7c4ddb", "#5a2fa8", "#3a1a73"]},
}


def set_theme(accent="red", mode="dark"):
    """Sets the module colors. The face always maps photo brightness to ramp brightness."""
    global BG, LINE, DIM, TEXT, SOFT, MUTED, REDS, FACE
    m = MODES[mode]
    BG, LINE, DIM, TEXT, SOFT, MUTED = m["BG"], m["LINE"], m["DIM"], m["TEXT"], m["SOFT"], m["MUTED"]
    REDS = ACCENTS[accent][mode]
    FACE = REDS if mode == "dark" else REDS[::-1]


set_theme()
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,'Liberation Mono',monospace"

# 5x7 pixel font
FONT = {
    "A": "01110 10001 10001 11111 10001 10001 10001", "B": "11110 10001 10001 11110 10001 10001 11110",
    "C": "01110 10001 10000 10000 10000 10001 01110", "D": "11110 10001 10001 10001 10001 10001 11110",
    "E": "11111 10000 10000 11110 10000 10000 11111", "F": "11111 10000 10000 11110 10000 10000 10000",
    "G": "01110 10001 10000 10111 10001 10001 01111", "H": "10001 10001 10001 11111 10001 10001 10001",
    "I": "01110 00100 00100 00100 00100 00100 01110", "J": "00111 00010 00010 00010 00010 10010 01100",
    "K": "10001 10010 10100 11000 10100 10010 10001", "L": "10000 10000 10000 10000 10000 10000 11111",
    "M": "10001 11011 10101 10101 10001 10001 10001", "N": "10001 10001 11001 10101 10011 10001 10001",
    "O": "01110 10001 10001 10001 10001 10001 01110", "P": "11110 10001 10001 11110 10000 10000 10000",
    "Q": "01110 10001 10001 10001 10101 10010 01101", "R": "11110 10001 10001 11110 10100 10010 10001",
    "S": "01111 10000 10000 01110 00001 00001 11110", "T": "11111 00100 00100 00100 00100 00100 00100",
    "U": "10001 10001 10001 10001 10001 10001 01110", "V": "10001 10001 10001 10001 10001 01010 00100",
    "W": "10001 10001 10001 10101 10101 10101 01010", "X": "10001 10001 01010 00100 01010 10001 10001",
    "Y": "10001 10001 01010 00100 00100 00100 00100", "Z": "11111 00001 00010 00100 01000 10000 11111",
    "0": "01110 10001 10011 10101 11001 10001 01110", "1": "00100 01100 00100 00100 00100 00100 01110",
    "2": "01110 10001 00001 00010 00100 01000 11111", "3": "11110 00001 00001 01110 00001 00001 11110",
    "4": "00010 00110 01010 10010 11111 00010 00010", "5": "11111 10000 11110 00001 00001 10001 01110",
    "6": "00110 01000 10000 11110 10001 10001 01110", "7": "11111 00001 00010 00100 01000 01000 01000",
    "8": "01110 10001 10001 01110 10001 10001 01110", "9": "01110 10001 10001 01111 00001 00010 01100",
    "-": "00000 00000 00000 11111 00000 00000 00000", ".": "00000 00000 00000 00000 00000 01100 01100",
    " ": "000 000 000 000 000 000 000",
}


# ---------- SVG helpers ----------
def svg(w, h, body, label, frame=True):
    css = (
        f"text{{font-family:{MONO}}}"
        ".r{opacity:0;animation:in .45s ease-out forwards}"
        "@keyframes in{to{opacity:1}}"
        "@media (prefers-reduced-motion:reduce){.r{animation:none;opacity:1}}"
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
        f'role="img" aria-label="{escape(label)}"><style>{css}</style>'
        + (f'<rect x=".5" y=".5" width="{w-1}" height="{h-1}" rx="12" fill="{BG}" stroke="{LINE}"/>' if frame else "")
        +         f"{body}</svg>"
    )


def txt(x, y, s, size=13, fill=TEXT, weight=400, anchor="start", extra=""):
    return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" font-weight="{weight}" '
            f'text-anchor="{anchor}" {extra}>{escape(str(s))}</text>')


def sq(x, y, s, fill, rx=1.5):
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="{s:.1f}" height="{s:.1f}" rx="{rx}" fill="{fill}"/>'


def title(x, y, name, cmd):
    return sq(x, y - 10, 10, REDS[4], 1.5) + txt(x + 18, y, name, 15, TEXT, 700) + \
        txt(x + 26 + len(name) * 9.2, y, cmd, 12, MUTED)


def fmt(n):
    return f"{n:,}"


# ---------- face ----------
def face_grid(photo, grid, keep_bg):
    """Photo -> grid x grid list of levels (0 = background, 1..6 = red shades)."""
    from PIL import Image, ImageOps  # only needed here
    im = ImageOps.exif_transpose(Image.open(photo)).convert("RGB")
    w, h = im.size
    s = min(w, h)
    left, top = (w - s) // 2, max(0, int((h - s) * 0.25))  # bias up: keep the head in tall photos
    small = im.crop((left, top, left + s, top + s)).resize((grid, grid), Image.BOX)
    px = [[small.getpixel((x, y)) for x in range(grid)] for y in range(grid)]

    fg = [[True] * grid for _ in range(grid)]
    if not keep_bg:
        c = (grid - 1) / 2
        rad = lambda x, y: math.hypot(x - c, y - c) / (grid / 2)  # noqa: E731
        med = lambda cs: [sorted(v[i] for v in cs)[len(cs) // 2] for i in range(3)]  # noqa: E731
        corners = [px[y][x] for y in (0, 1, grid - 2, grid - 1) for x in (0, 1, grid - 2, grid - 1)]
        inside_top = [px[y][x] for y in range(grid) for x in range(grid) if 0.8 < rad(x, y) < 0.9 and y < c * 0.6]
        # round avatar (dark corners, light circle) -> drop everything outside the circle
        # (all 4 corners must match: a normal photo often has a light top and a dark shirt at the bottom)
        uniform = max(math.dist(a, med(corners)) for a in corners) < 40
        circle = uniform and math.dist(med(corners), med(inside_top)) > 80
        if circle:
            outside = [[rad(x, y) > 0.93 for x in range(grid)] for y in range(grid)]
            bgc = med(inside_top)
            seeds = [(x, y) for y in range(grid) for x in range(grid) if 0.8 < rad(x, y) <= 0.93]
        else:
            outside = [[False] * grid for _ in range(grid)]
            bgc = med([px[y][x] for y in range(grid) for x in range(grid) if x in (0, grid - 1) or y in (0, grid - 1)])
            seeds = [(x, y) for y in range(grid) for x in range(grid) if x in (0, grid - 1) or y in (0, grid - 1)]
        for y in range(grid):
            for x in range(grid):
                if outside[y][x]:
                    fg[y][x] = False
        near = [[not outside[y][x] and math.dist(px[y][x], bgc) < 42 for x in range(grid)] for y in range(grid)]
        # background = bg-colored cells reachable from the edge; holes inside the face stay
        stack = [(x, y) for x, y in seeds if near[y][x]]
        seen = set(stack)
        while stack:
            x, y = stack.pop()
            fg[y][x] = False
            for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if 0 <= nx < grid and 0 <= ny < grid and (nx, ny) not in seen and near[ny][nx]:
                    seen.add((nx, ny))
                    stack.append((nx, ny))

    lum = {(x, y): 0.299 * r + 0.587 * g + 0.114 * b
           for y, row in enumerate(px) for x, (r, g, b) in enumerate(row) if fg[y][x]}
    vals = sorted(lum.values()) or [0, 255]
    lo, hi = vals[int(len(vals) * 0.03)], vals[int(len(vals) * 0.97) - 1]
    out = [[0] * grid for _ in range(grid)]
    for (x, y), v in lum.items():
        t = min(1, max(0, (v - lo) / max(1, hi - lo))) ** 0.85
        out[y][x] = 1 + round(t * 5)
    return out


def demo_grid(grid):
    """A simple shaded circle, used when no photo was ever given."""
    c = (grid - 1) / 2
    out = []
    for y in range(grid):
        row = []
        for x in range(grid):
            d = math.hypot((x - c) / (grid * 0.36), (y - c) / (grid * 0.44))
            row.append(0 if d > 1 else 1 + round((1 - d) * 5 * (0.6 + 0.4 * (x < c))))
        out.append(row)
    return out


# ---------- sections ----------
def header(cfg, grid, text=None, muted=None):
    """No card behind it. text/muted override the colors (light-mode copy)."""
    TEXT_, MUTED_ = text or TEXT, muted or MUTED
    n = len(grid)
    face_px, pad = 264, 28
    pitch = face_px / n
    body = []
    for y, row in enumerate(grid):
        # background cells are left empty; square corners stay nearly sharp
        cells = "".join(sq(pad + x * pitch, pad + y * pitch, pitch * 0.84, FACE[v - 1], 0.4)
                        for x, v in enumerate(row) if v)
        body.append(f'<g class="r" style="animation-delay:{y * 0.025:.3f}s">{cells}</g>')

    word = cfg["display_name"].upper()
    glyphs = [FONT.get(ch, FONT[" "]).split() for ch in word]
    cols = sum(len(g[0]) + 1 for g in glyphs) - 1
    x0 = pad + face_px + 40
    cell = min(14, (W - x0 - pad) / cols)
    y0 = pad + 18
    cx = 0
    for gi, g in enumerate(glyphs):
        for gy, line in enumerate(g):
            for gx, bit in enumerate(line):
                if bit == "1":
                    body.append(f'<g class="r" style="animation-delay:{0.6 + (cx + gx) * 0.03:.3f}s">'
                                f'{sq(x0 + (cx + gx) * cell, y0 + gy * cell, cell * 0.86, REDS[5 if (gx + gy) % 5 else 4], 1.5)}</g>')
        cx += len(g[0]) + 1
    ty = y0 + 7 * cell + 40
    body.append(txt(x0, ty, cfg["tagline"], 15, TEXT_, 700))
    body.append(sq(x0, ty + 18, 8, REDS[4], 1) + txt(x0 + 16, ty + 26, cfg.get("location", ""), 12, MUTED_))
    return svg(W, face_px + pad * 2, "".join(body), f'{cfg["display_name"]}: {cfg["tagline"]}', frame=False)


def about(cfg):
    items = cfg["about"]
    row, top = 30, 62
    h = top + row * len(items) + 14
    body = [title(28, 38, "about", "git log --graph")]
    x = 40
    body.append(f'<line x1="{x}" y1="{top - 6}" x2="{x}" y2="{top + row * (len(items) - 1)}" stroke="{REDS[3]}" stroke-width="2"/>')
    for i, msg in enumerate(items):
        y = top + i * row
        short = hashlib.sha1(msg.encode()).hexdigest()[:7]
        head = "(HEAD -> main) " if i == 0 else ""
        body.append(f'<g class="r" style="animation-delay:{i * 0.12:.2f}s">')
        body.append(sq(x - 5, y - 5, 10, REDS[5] if i == 0 else REDS[3], 2))
        body.append(txt(x + 18, y + 4, short, 13, REDS[4]))
        line = (head + msg)
        if len(line) > 88:
            line = line[:87] + "…"
        body.append(txt(x + 88, y + 4, line, 13, TEXT if i == 0 else SOFT, 700 if i == 0 else 400))
        body.append("</g>")
    return svg(W, h, "".join(body), "about: " + "; ".join(items))


def stack(cfg):
    """Chips. cfg["stack"] is a list, or {group: [items]} to show one labeled row block per group."""
    groups = cfg["stack"] if isinstance(cfg["stack"], dict) else {"": cfg["stack"]}
    labeled = any(groups)
    body = [title(28, 38, "stack", "ls ~/stack")]
    x0 = 150 if labeled else 28
    y, i, every = 62, 0, []
    for group, items in groups.items():
        if labeled:
            body.append(txt(28, y + 19, group + "/", 12, MUTED))
        x = x0
        for name in items:
            w = round(len(name) * 7.4 + 34)
            if x + w > W - 28:
                x, y = x0, y + 36
            body.append(f'<g class="r" style="animation-delay:{i * 0.04:.2f}s">'
                        f'<rect x="{x}" y="{y}" width="{w}" height="28" rx="6" fill="{DIM}" stroke="{LINE}"/>'
                        f'{sq(x + 11, y + 10, 8, REDS[i % 3 + 3], 1.5)}{txt(x + 26, y + 18.5, name, 12, TEXT)}</g>')
            x += w + 8
            i += 1
            every.append(name)
        y += 36 + (10 if labeled else 0)
    return svg(W, y + 8, "".join(body), "stack: " + ", ".join(every))


def stats(st):
    h = 320
    body = [title(28, 38, "stats", "gh api /users/me")]
    contribs = sum(c for _, c in st["calendar"])
    bars = [("contributions", contribs), ("commits", st["commits"]), ("repos", st["repos"]),
            ("stars", st["stars"]), ("followers", st["followers"])]
    if not contribs:  # no token: no calendar, show PRs instead
        bars[0] = ("PRs", st["prs"])
    top_v = max(v for _, v in bars) or 1
    base, maxrows, s, gap = 272, 11, 13, 3
    for i, (label, v) in enumerate(bars):
        x = 40 + i * 78
        rows = max(1, round(math.log10(v + 1) / math.log10(top_v + 1) * maxrows)) if v else 0
        cells = "".join(sq(x + c * (s + gap), base - (r + 1) * (s + gap), s, REDS[min(5, 2 + r * 4 // maxrows)], 1.5)
                        for r in range(rows) for c in range(3))
        body.append(f'<g class="r" style="animation-delay:{i * 0.1:.1f}s">{cells}</g>')
        body.append(txt(x + 22, base - rows * (s + gap) - 10, fmt(v), 13, TEXT, 700, "middle"))
        body.append(txt(x + 22, base + 22, label, 12, MUTED, 400, "middle"))

    # languages waffle: 10 x 10 squares
    all_total = sum(v for _, v in st["languages"]) or 1
    langs = [kv for kv in st["languages"] if kv[1] / all_total >= 0.01][:5]  # hide languages under 1%
    total = sum(v for _, v in langs) or 1
    counts = [round(v / total * 100) for _, v in langs]
    if counts:
        counts[0] += 100 - sum(counts)
    fills = [REDS[5 - k] for k in range(len(counts)) for _ in range(counts[k])]
    fills += [DIM] * (100 - len(fills))
    wx, wy, ws = 470, 74, 16
    body.append(txt(wx, 70, "languages", 12, MUTED))
    for k, f in enumerate(fills):
        body.append(sq(wx + (k % 10) * (ws + 2), wy + 8 + (k // 10) * (ws + 2), ws, f, 2))
    for k, ((name, _), c) in enumerate(zip(langs, counts)):
        ly = wy + 22 + k * 26
        body.append(sq(wx + 196, ly - 10, 10, REDS[5 - k], 2) + txt(wx + 214, ly, name[:12], 13, TEXT)
                    + txt(W - 28, ly, f"{c}%", 13, MUTED, 400, "end"))
    return svg(W, h, "".join(body), "stats: " + ", ".join(f"{v} {k}" for k, v in bars))


def streak(st):
    days = st["calendar"]  # list of (date, count), oldest first, ~1 year
    if not days:
        return None
    first = dt.date.fromisoformat(days[0][0])
    offset = (first.weekday() + 1) % 7  # GitHub weeks start on Sunday
    weeks = (len(days) + offset + 6) // 7
    pitch = min(14, (W - 56) / weeks)
    s = pitch - 2.5
    mx = max(c for _, c in days) or 1
    body = [title(28, 38, "streak", "git log --since=1.year")]
    for i, (_, c) in enumerate(days):
        k = i + offset
        lvl = 0 if c == 0 else 1 + min(5, int(math.sqrt(c / mx) * 6))
        body.append(sq(28 + (k // 7) * pitch, 60 + (k % 7) * pitch, s, REDS[lvl - 1] if lvl else DIM, 2))
    cur = 0
    for _, c in reversed(days if days[-1][1] else days[:-1]):  # today may still be empty
        if not c:
            break
        cur += 1
    best = run = 0
    for _, c in days:
        run = run + 1 if c else 0
        best = max(best, run)
    y = 60 + 7 * pitch + 44
    for j, (v, label) in enumerate([(f"{cur} day" + "s" * (cur != 1), "current streak"), (f"{best} day" + "s" * (best != 1), "longest streak"),
                                    (fmt(sum(c for _, c in days)), "contributions this year")]):
        x = 28 + j * 260
        body.append(txt(x, y, v, 22, REDS[5] if j == 0 else TEXT, 700) + txt(x, y + 20, label, 12, MUTED))
    return svg(W, int(y + 40), "".join(body), f"streak: {cur} days, longest {best} days")


def project(p, i):
    w, h = 412, 150
    body = [sq(24, 26, 10, REDS[4], 2), txt(42, 36, p["name"], 15, TEXT, 700),
            txt(w - 24, 36, "↗", 15, MUTED, 400, "end")]
    words, line, lines = p["desc"].split(), "", []
    for wd in words:
        if len(line) + len(wd) + 1 > 44:
            lines.append(line)
            line = wd
        else:
            line = (line + " " + wd).strip()
    lines.append(line)
    for k, l in enumerate(lines[:3]):
        body.append(txt(24, 66 + k * 20, l, 13, SOFT))
    body.append(txt(24, h - 22, "  ".join(p.get("tags", [])), 12, REDS[4]))
    return svg(w, h, f'<g class="r" style="animation-delay:{i * 0.1:.1f}s">{"".join(body)}</g>', p["name"])


def footer(cfg):
    body = [title(28, 38, "contact", "git push origin main")]
    n, s = 50, 12
    for k in range(n):
        body.append(f'<g class="r" style="animation-delay:{k * 0.03:.2f}s">'
                    f'{sq(28 + k * (s + 3), 58, s, REDS[3 + (k % 3 == 0)], 1.5)}</g>')
    body.append(txt(28, 100, "Writing objects: 100% — say hi:", 13, MUTED))
    body.append(txt(28, 124, "   ".join(l["label"] for l in cfg["links"]), 13, TEXT, 700))
    return svg(W, 148, "".join(body), "contact")


# ---------- GitHub data ----------
def token():
    t = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if t:
        return t
    try:
        return subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=10).stdout.strip() or None
    except Exception:
        return None


def api(url, tok, data=None):
    req = urllib.request.Request(url, data=json.dumps(data).encode() if data else None,
                                 headers={"User-Agent": "profile-readme-builder", "Accept": "application/vnd.github+json"})
    if tok:
        req.add_header("Authorization", f"Bearer {tok}")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def fetch_stats(user, skip=()):
    tok = token()
    u = api(f"https://api.github.com/users/{user}", tok)
    repos, page = [], 1
    while True:
        batch = api(f"https://api.github.com/users/{user}/repos?per_page=100&type=owner&page={page}", tok)
        repos += batch
        if len(batch) < 100:
            break
        page += 1
    own = [r for r in repos if not r["fork"]]
    langs = {}
    for r in own:  # real bytes per language; notebooks count as Python
        if r["name"] in skip:
            continue
        for lang, n in api(r["languages_url"], tok).items():
            lang = "Python" if lang == "Jupyter Notebook" else lang
            langs[lang] = langs.get(lang, 0) + n
    st = {"repos": u["public_repos"], "stars": sum(r["stargazers_count"] for r in own),
          "followers": u["followers"], "languages": sorted(langs.items(), key=lambda kv: -kv[1]),
          "commits": 0, "prs": 0, "issues": 0, "calendar": []}
    if tok:
        q = """query($u:String!){user(login:$u){contributionsCollection{
          totalCommitContributions totalPullRequestContributions totalIssueContributions
          contributionCalendar{weeks{contributionDays{date contributionCount}}}}}}"""
        cc = api("https://api.github.com/graphql", tok, {"query": q, "variables": {"u": user}})
        cc = cc["data"]["user"]["contributionsCollection"]
        st["commits"] = cc["totalCommitContributions"]
        st["prs"] = cc["totalPullRequestContributions"]
        st["issues"] = cc["totalIssueContributions"]
        st["calendar"] = [(d["date"], d["contributionCount"])
                          for w in cc["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
    else:
        print("note: no GitHub token found, so commits/PRs/issues and the streak calendar are skipped")
    return st


def demo_stats():
    rnd = random.Random(7)
    today = dt.date.today()
    cal = [((today - dt.timedelta(days=364 - i)).isoformat(),
            0 if rnd.random() < 0.3 else int(rnd.expovariate(1 / 6))) for i in range(365)]
    return {"repos": 24, "stars": 312, "followers": 312, "commits": 1878, "prs": 64, "issues": 23,
            "languages": [("Python", 46), ("TypeScript", 28), ("JavaScript", 12), ("HTML", 8), ("Shell", 6)],
            "calendar": cal}


# ---------- README ----------
def readme(cfg, has_streak):
    img = lambda f, alt: f'<img src="assets/{f}" width="100%" alt="{escape(alt)}">'
    head = ('<picture><source media="(prefers-color-scheme: light)" srcset="assets/header-light.svg">'
            + img("header.svg", cfg["display_name"] + " — " + cfg["tagline"]) + "</picture>")
    parts = [f'<p align="center">{head}</p>',
             img("about.svg", "about"), img("stack.svg", "stack"), img("stats.svg", "stats")]
    if has_streak:
        parts.append(img("streak.svg", "contribution streak"))
    cards = [f'<a href="{escape(p["url"])}"><img src="assets/project-{i + 1}.svg" width="49%" alt="{escape(p["name"])}"></a>'
             for i, p in enumerate(cfg["projects"])]
    parts.append("<p>\n" + "\n".join(cards) + "\n</p>")
    parts.append(img("footer.svg", "contact"))
    links = " · ".join(f'<a href="{escape(l["url"])}">{escape(l["label"])}</a>' for l in cfg["links"])
    parts.append(f'<p align="center">{links}</p>')
    return "<!-- Built by build.py from profile.json. Edit profile.json, not this file. -->\n" + "\n\n".join(parts) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--photo", help="your photo; rebuilds the square face")
    ap.add_argument("--grid", type=int, default=96, help="squares per side of the face (default 96)")
    ap.add_argument("--keep-bg", action="store_true", help="do not remove the photo background")
    ap.add_argument("--accent", choices=sorted(ACCENTS), help="color; overrides profile.json theme")
    ap.add_argument("--mode", choices=sorted(MODES), help="dark or light; overrides profile.json theme")
    ap.add_argument("--demo", action="store_true", help="use fake stats for a local preview")
    a = ap.parse_args()

    cfg = json.loads((ROOT / "profile.json").read_text(encoding="utf-8"))
    th = cfg.get("theme", {})
    set_theme(a.accent or th.get("accent", "red"), a.mode or th.get("mode", "dark"))
    ASSETS.mkdir(exist_ok=True)
    if a.photo:
        grid = face_grid(a.photo, a.grid, a.keep_bg)
        FACE_CACHE.write_text(json.dumps(grid), encoding="utf-8")
    elif FACE_CACHE.exists():
        grid = json.loads(FACE_CACHE.read_text(encoding="utf-8"))
    else:
        grid = demo_grid(a.grid)

    st = demo_stats() if a.demo else fetch_stats(cfg["github_user"], cfg.get("language_skip_repos", []))
    out = {"header.svg": header(cfg, grid),
           "header-light.svg": header(cfg, grid, MODES["light"]["TEXT"], MODES["light"]["MUTED"]), "about.svg": about(cfg), "stack.svg": stack(cfg),
           "stats.svg": stats(st), "footer.svg": footer(cfg)}
    s = streak(st)
    if s:
        out["streak.svg"] = s
    for i, p in enumerate(cfg["projects"]):
        out[f"project-{i + 1}.svg"] = project(p, i)
    for name, content in out.items():
        (ASSETS / name).write_text(content, encoding="utf-8")
    (ROOT / "README.md").write_text(readme(cfg, bool(s)), encoding="utf-8")
    print(f"built {len(out)} SVGs + README.md")


if __name__ == "__main__":
    main()
