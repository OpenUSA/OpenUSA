#!/usr/bin/env python3
"""
Retina-Sharp Studio-Lit Orthographic 3D GitHub Contribution Snake Generator (NYU Edition).

Renders a seamless, pure-white (#FFFFFF) Retina-resolution (1600x500)
orthographic 3D snake animation eating raised ceramic-style contribution
blocks on a 53x7 GitHub grid, paired with the official NYU Violet (#57068C)
Torch & Wordmark lockup below.

Usage:
    # Demo mode (no token required)
    python3 generate_snake.py --output github_snake_nyu_3d.gif

    # Live GitHub user mode (used in GitHub Actions)
    GITHUB_TOKEN=ghp_xxx python3 generate_snake.py --username YOUR_USERNAME --output github_snake_nyu_3d.gif
"""

import argparse
import json
import math
import os
import random
import shutil
import subprocess
import tempfile
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

# ---------------------------------------------------------------------------
# Visual Design Constants (Retina 1600x500, rendered at 2x SSAA -> 3200x1000)
# ---------------------------------------------------------------------------
COLS = 53
ROWS = 7

OUT_W = 1600
OUT_H = 500
DPI_MULT = OUT_W / 960.0
SSAA = 2
SCALE = DPI_MULT * SSAA
W = OUT_W * SSAA
H = OUT_H * SSAA

FPS = 20
BG_COLOR = (255, 255, 255)

# Square-pitch grid geometry
PITCH_X = 16.0 * SCALE
PITCH_Y = 16.0 * SCALE
TILE_W = 12.2 * SCALE
TILE_H = 12.2 * SCALE
TILE_RADIUS = 2.4 * SCALE

GRID_W = (COLS - 1) * PITCH_X + TILE_W
GRID_H = (ROWS - 1) * PITCH_Y + TILE_H
ORIGIN_X = (W - GRID_W) / 2.0
ORIGIN_Y = 48.0 * SCALE

# Official NYU Brand Palette
NYU_VIOLET = (87, 6, 140)             # #57068C (Primary)
NYU_DEEP_VIOLET = (51, 6, 98)         # #330662
NYU_MED_VIOLET = (112, 43, 157)       # #702B9D
NYU_ULTRA_VIOLET = (137, 0, 225)      # #8900E1
NYU_LIGHT_VIOLET_1 = (171, 130, 197)  # #AB82C5
NYU_LIGHT_VIOLET_2 = (238, 230, 243)  # #EEE6F3
NYU_DARK_GRAY = (64, 64, 64)          # #404040

# Studio palette: Recessed porcelain socket + Botanical Jade/Emerald 3D blocks
SOCKET_FILL = (241, 245, 249)         # #F1F5F9
SOCKET_SHADOW = (224, 231, 239)       # #E0E7EF

LEVEL_STYLES = {
    1: ((167, 243, 208), (134, 239, 172), (74, 222, 128),  (220, 252, 231), 2.8),
    2: ((74, 222, 128),  (52, 211, 153),  (16, 185, 129),  (167, 243, 208), 5.0),
    3: ((16, 185, 129),  (5, 150, 105),   (4, 120, 87),    (110, 231, 183), 7.2),
    4: ((5, 150, 105),   (4, 120, 87),    (6, 95, 70),     (52, 211, 153),  9.5),
}

SNAKE_COLORS = [
    NYU_VIOLET,
    NYU_MED_VIOLET,
    NYU_ULTRA_VIOLET,
    NYU_LIGHT_VIOLET_1,
]


# ---------------------------------------------------------------------------
# Font & Vector Curve Helpers
# ---------------------------------------------------------------------------
def load_font(size_px: int, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates_bold = [
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]
    candidates_reg = [
        "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    for path in (candidates_bold if bold else candidates_reg):
        if os.path.exists(path):
            return ImageFont.truetype(path, size_px)
    return ImageFont.load_default()


def cubic_bezier(
    p0: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
    steps: int = 32,
) -> list[tuple[float, float]]:
    pts = []
    for i in range(steps + 1):
        t = i / steps
        mt = 1.0 - t
        x = mt**3 * p0[0] + 3 * mt**2 * t * p1[0] + 3 * mt * t**2 * p2[0] + t**3 * p3[0]
        y = mt**3 * p0[1] + 3 * mt**2 * t * p1[1] + 3 * mt * t**2 * p2[1] + t**3 * p3[1]
        pts.append((x, y))
    return pts


def draw_nyu_torch_plaque(img: Image.Image, x0: float, y0: float, size: float) -> None:
    sub = 4
    s = int(round(size * sub))
    plaque = Image.new("RGBA", (s, s), (*NYU_VIOLET, 255))
    d = ImageDraw.Draw(plaque)

    def P(nx: float, ny: float) -> tuple[float, float]:
        return (nx * s, ny * s)

    d.polygon([P(0.455, 1.000), P(0.440, 0.615), P(0.560, 0.615), P(0.545, 1.000)], fill=(255, 255, 255, 255))
    d.polygon([P(0.365, 0.615), P(0.348, 0.568), P(0.652, 0.568), P(0.635, 0.615)], fill=(255, 255, 255, 255))
    d.polygon([P(0.382, 0.548), P(0.320, 0.458), P(0.680, 0.458), P(0.618, 0.548)], fill=(255, 255, 255, 255))
    flame_right = cubic_bezier(P(0.615, 0.440), P(0.715, 0.340), P(0.625, 0.205), P(0.515, 0.115), steps=36)
    flame_left_top = cubic_bezier(P(0.515, 0.115), P(0.495, 0.215), P(0.355, 0.275), P(0.385, 0.440), steps=36)
    d.polygon(flame_right + flame_left_top[1:], fill=(255, 255, 255, 255))
    tongue_l = cubic_bezier(P(0.395, 0.440), P(0.315, 0.365), P(0.335, 0.275), P(0.395, 0.225), steps=24)
    tongue_r = cubic_bezier(P(0.395, 0.225), P(0.385, 0.300), P(0.435, 0.360), P(0.450, 0.440), steps=24)
    d.polygon(tongue_l + tongue_r[1:], fill=(255, 255, 255, 255))
    inner_r = cubic_bezier(P(0.525, 0.422), P(0.578, 0.360), P(0.545, 0.285), P(0.502, 0.235), steps=24)
    inner_l = cubic_bezier(P(0.502, 0.235), P(0.492, 0.295), P(0.448, 0.355), P(0.478, 0.422), steps=24)
    d.polygon(inner_r + inner_l[1:], fill=(*NYU_VIOLET, 255))

    target_sz = int(round(size))
    plaque_resized = plaque.resize((target_sz, target_sz), Image.Resampling.LANCZOS)

    sh_layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    sh_draw = ImageDraw.Draw(sh_layer)
    sh_draw.rectangle(
        [x0 + 1.0 * SCALE, y0 + 1.4 * SCALE, x0 + target_sz + 1.0 * SCALE, y0 + target_sz + 1.4 * SCALE],
        fill=(51, 6, 98, 28),
    )
    sh_layer = sh_layer.filter(ImageFilter.GaussianBlur(radius=1.2 * SCALE))
    img.alpha_composite(sh_layer)
    img.alpha_composite(plaque_resized, (int(round(x0)), int(round(y0))))


def draw_nyu_footer_lockup(img: Image.Image) -> None:
    draw = ImageDraw.Draw(img)

    sep_y = ORIGIN_Y + GRID_H + 34.0 * SCALE
    sep_margin = ORIGIN_X + 18.0 * SCALE
    draw.line(
        [(sep_margin, sep_y), (W - sep_margin, sep_y)],
        fill=(*NYU_LIGHT_VIOLET_2, 255),
        width=max(2, int(round(1.0 * SCALE))),
    )

    plaque_sz = 38.0 * SCALE
    gap_plaque_nyu = 11.0 * SCALE
    gap_rule = 16.0 * SCALE

    font_nyu = load_font(int(round(36.0 * SCALE)), bold=True)
    font_sub = load_font(int(round(14.5 * SCALE)), bold=True)

    nyu_text = "NYU"
    sub_text = "NEW YORK UNIVERSITY"

    nyu_bbox = draw.textbbox((0, 0), nyu_text, font=font_nyu)
    nyu_w = nyu_bbox[2] - nyu_bbox[0]
    nyu_h = nyu_bbox[3] - nyu_bbox[1]

    sub_tracking = 2.6 * SCALE
    sub_char_widths = [draw.textlength(ch, font=font_sub) for ch in sub_text]
    sub_w = sum(sub_char_widths) + sub_tracking * (len(sub_text) - 1)
    sub_bbox = draw.textbbox((0, 0), "NYU", font=font_sub)
    sub_h = sub_bbox[3] - sub_bbox[1]

    total_w = plaque_sz + gap_plaque_nyu + nyu_w + gap_rule + 1.5 * SCALE + gap_rule + sub_w
    start_x = (W - total_w) / 2.0
    lockup_y = sep_y + 22.0 * SCALE

    draw_nyu_torch_plaque(img, start_x, lockup_y, plaque_sz)

    nyu_x = start_x + plaque_sz + gap_plaque_nyu - nyu_bbox[0]
    nyu_y = lockup_y + (plaque_sz - nyu_h) / 2.0 - nyu_bbox[1] - 0.5 * SCALE
    draw.text((nyu_x, nyu_y), nyu_text, font=font_nyu, fill=(*NYU_VIOLET, 255))

    rule_x = start_x + plaque_sz + gap_plaque_nyu + nyu_w + gap_rule
    draw.line(
        [(rule_x, lockup_y + 5.0 * SCALE), (rule_x, lockup_y + plaque_sz - 5.0 * SCALE)],
        fill=(210, 210, 210, 255),
        width=max(2, int(round(1.1 * SCALE))),
    )

    cur_x = rule_x + 1.5 * SCALE + gap_rule
    sub_y = lockup_y + (plaque_sz - sub_h) / 2.0 - sub_bbox[1]
    for ch, cw in zip(sub_text, sub_char_widths):
        draw.text((cur_x, sub_y), ch, font=font_sub, fill=(*NYU_DARK_GRAY, 255))
        cur_x += cw + sub_tracking


# ---------------------------------------------------------------------------
# GitHub Contribution Data Fetching & Demo Generator
# ---------------------------------------------------------------------------
def fetch_github_contributions(username: str, token: str) -> list[list[int]]:
    query = """
    query($login: String!) {
      user(login: $login) {
        contributionsCollection {
          contributionCalendar {
            weeks {
              contributionDays {
                contributionLevel
              }
            }
          }
        }
      }
    }
    """
    level_map = {
        "NONE": 0,
        "FIRST_QUARTILE": 1,
        "SECOND_QUARTILE": 2,
        "THIRD_QUARTILE": 3,
        "FOURTH_QUARTILE": 4,
    }
    payload = json.dumps({"query": query, "variables": {"login": username}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "github-3d-snake-generator",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    weeks = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    grid = [[0 for _ in range(COLS)] for _ in range(ROWS)]
    weeks = weeks[-COLS:]
    offset = COLS - len(weeks)
    for w_idx, week in enumerate(weeks):
        col = offset + w_idx
        for r_idx, day in enumerate(week["contributionDays"]):
            if r_idx < ROWS:
                grid[r_idx][col] = level_map.get(day["contributionLevel"], 0)
    return grid


def generate_demo_grid(seed: int = 2026) -> list[list[int]]:
    rng = random.Random(seed)
    grid = [[0 for _ in range(COLS)] for _ in range(ROWS)]
    for c in range(COLS):
        wave = 0.68 + 0.28 * math.sin(c * 0.26 + 0.4) + 0.14 * math.cos(c * 0.13)
        for r in range(ROWS):
            day_factor = 1.0 if 1 <= r <= 5 else 0.58
            p = rng.random()
            activity = max(0.35, min(1.05, wave * day_factor))
            if p < 0.13 * activity:
                grid[r][c] = 4
            elif p < 0.29 * activity:
                grid[r][c] = 3
            elif p < 0.49 * activity:
                grid[r][c] = 2
            elif p < 0.68 * activity:
                grid[r][c] = 1
            else:
                grid[r][c] = 0
    return grid


# ---------------------------------------------------------------------------
# Path Planning
# ---------------------------------------------------------------------------
def build_snake_path(grid: list[list[int]]) -> list[tuple[float, float]]:
    waypoints: list[tuple[float, float]] = [(-4.0, 3.0), (-2.0, 3.0), (-0.5, 3.0)]
    cur_r = 3

    for c in range(COLS):
        active_rows = [r for r in range(ROWS) if grid[r][c] > 0]
        if not active_rows:
            waypoints.append((float(c), float(cur_r)))
            continue

        top_r = min(active_rows)
        bot_r = max(active_rows)

        if abs(cur_r - top_r) <= abs(cur_r - bot_r):
            target_order = list(range(top_r, bot_r + 1))
        else:
            target_order = list(range(bot_r, top_r - 1, -1))

        if waypoints[-1] != (float(c), float(cur_r)):
            waypoints.append((float(c), float(cur_r)))

        start_r = target_order[0]
        if start_r != cur_r:
            step = 1 if start_r > cur_r else -1
            for rr in range(cur_r + step, start_r + step, step):
                waypoints.append((float(c), float(rr)))
            cur_r = start_r

        for rr in target_order[1:]:
            waypoints.append((float(c), float(rr)))
            cur_r = rr

    waypoints.extend([
        (float(COLS), float(cur_r)),
        (float(COLS + 2), float(cur_r)),
        (float(COLS + 5), float(cur_r)),
        (float(COLS + 9), float(cur_r)),
    ])

    cleaned = [waypoints[0]]
    for pt in waypoints[1:]:
        if abs(pt[0] - cleaned[-1][0]) > 1e-6 or abs(pt[1] - cleaned[-1][1]) > 1e-6:
            cleaned.append(pt)
    return cleaned


def resample_smooth_path(waypoints: list[tuple[float, float]], samples_per_unit: float = 10.0) -> list[tuple[float, float]]:
    pts = list(waypoints)
    for _ in range(3):
        new_pts = [pts[0]]
        for i in range(len(pts) - 1):
            p0, p1 = pts[i], pts[i + 1]
            new_pts.append((0.75 * p0[0] + 0.25 * p1[0], 0.75 * p0[1] + 0.25 * p1[1]))
            new_pts.append((0.25 * p0[0] + 0.75 * p1[0], 0.25 * p0[1] + 0.75 * p1[1]))
        new_pts.append(pts[-1])
        pts = new_pts

    cum_len = [0.0]
    for i in range(1, len(pts)):
        cum_len.append(cum_len[-1] + math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]))

    total_len = cum_len[-1]
    n_samples = max(2, int(total_len * samples_per_unit))
    dense: list[tuple[float, float]] = []
    idx = 0
    for s_i in range(n_samples + 1):
        target = total_len * (s_i / n_samples)
        while idx < len(cum_len) - 2 and cum_len[idx + 1] < target:
            idx += 1
        seg_len = cum_len[idx + 1] - cum_len[idx]
        t = (target - cum_len[idx]) / seg_len if seg_len > 1e-9 else 0.0
        dense.append((
            pts[idx][0] + t * (pts[idx + 1][0] - pts[idx][0]),
            pts[idx][1] + t * (pts[idx + 1][1] - pts[idx][1]),
        ))
    return dense


# ---------------------------------------------------------------------------
# Color & Geometry Helpers
# ---------------------------------------------------------------------------
def lerp_color(c1: tuple[int, int, int], c2: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    return (
        int(round(c1[0] + (c2[0] - c1[0]) * t)),
        int(round(c1[1] + (c2[1] - c1[1]) * t)),
        int(round(c1[2] + (c2[2] - c1[2]) * t)),
    )


def sample_snake_color(t: float) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    n = len(SNAKE_COLORS) - 1
    scaled = t * n
    i = min(n - 1, int(scaled))
    return lerp_color(SNAKE_COLORS[i], SNAKE_COLORS[i + 1], scaled - i)


def cell_center_px(col: float, row: float) -> tuple[float, float]:
    return ORIGIN_X + col * PITCH_X + TILE_W / 2.0, ORIGIN_Y + row * PITCH_Y + TILE_H / 2.0


def ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def ease_in_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 4 * t * t * t if t < 0.5 else 1 - ((-2 * t + 2) ** 3) / 2


# ---------------------------------------------------------------------------
# Orthographic 3D Studio Renderer
# ---------------------------------------------------------------------------
def draw_base_board() -> Image.Image:
    img = Image.new("RGBA", (W, H), (*BG_COLOR, 255))
    draw = ImageDraw.Draw(img)

    for r in range(ROWS):
        for c in range(COLS):
            x0 = ORIGIN_X + c * PITCH_X
            y0 = ORIGIN_Y + r * PITCH_Y
            x1 = x0 + TILE_W
            y1 = y0 + TILE_H
            draw.rounded_rectangle([x0, y0, x1, y1], radius=TILE_RADIUS, fill=(*SOCKET_SHADOW, 255))
            draw.rounded_rectangle([x0, y0 + 1.0 * SCALE, x1, y1], radius=TILE_RADIUS, fill=(*SOCKET_FILL, 255))

    draw_nyu_footer_lockup(img)
    return img


def draw_3d_tile(
    draw_main: ImageDraw.ImageDraw,
    draw_shadow: ImageDraw.ImageDraw,
    col: int,
    row: int,
    level: int,
    elev_factor: float,
) -> None:
    if level <= 0 or elev_factor <= 0.02:
        return

    top_light, top_dark, wall_col, rim_col, max_h_1x = LEVEL_STYLES[level]
    h = max_h_1x * SCALE * elev_factor

    x0 = ORIGIN_X + col * PITCH_X
    y0 = ORIGIN_Y + row * PITCH_Y
    x1 = x0 + TILE_W
    y1 = y0 + TILE_H

    sh_dx = 0.30 * h + 0.9 * SCALE
    sh_dy = 0.36 * h + 1.1 * SCALE
    sh_alpha = int(min(62, 18 + 3.0 * (h / SCALE)))
    draw_shadow.rounded_rectangle(
        [x0 + sh_dx, y0 + sh_dy, x1 + sh_dx, y1 + sh_dy],
        radius=TILE_RADIUS,
        fill=(30, 41, 59, sh_alpha),
    )

    top_y0 = y0 - h
    top_y1 = y1 - h
    draw_main.rounded_rectangle(
        [x0, top_y0 + TILE_RADIUS * 0.5, x1, y1],
        radius=TILE_RADIUS,
        fill=(*wall_col, 255),
    )
    base_dark = lerp_color(wall_col, (6, 78, 59), 0.32)
    draw_main.rounded_rectangle(
        [x0, y1 - 1.8 * SCALE, x1, y1],
        radius=TILE_RADIUS * 0.5,
        fill=(*base_dark, 255),
    )

    draw_main.rounded_rectangle(
        [x0, top_y0, x1, top_y1],
        radius=TILE_RADIUS,
        fill=(*top_dark, 255),
    )
    draw_main.rounded_rectangle(
        [x0 + 0.5 * SCALE, top_y0 + 0.5 * SCALE, x1 - 0.5 * SCALE, top_y1 - 1.3 * SCALE],
        radius=max(1.0, TILE_RADIUS - 0.45 * SCALE),
        fill=(*top_light, 255),
    )
    draw_main.line(
        [(x0 + TILE_RADIUS, top_y0 + 0.8 * SCALE), (x1 - TILE_RADIUS, top_y0 + 0.8 * SCALE)],
        fill=(*rim_col, 225),
        width=max(2, int(round(0.9 * SCALE))),
    )


def draw_eat_ripple(draw_main: ImageDraw.ImageDraw, col: int, row: int, age: float) -> None:
    if age < 0.0 or age > 1.0:
        return
    cx, cy = cell_center_px(col, row)
    t = ease_out_cubic(age)
    half = (TILE_W * 0.48) + t * (4.6 * SCALE)
    alpha = int(170 * (1.0 - age) ** 1.5)
    if alpha <= 4:
        return
    draw_main.rounded_rectangle(
        [cx - half, cy - half, cx + half, cy + half],
        radius=TILE_RADIUS + t * 1.6 * SCALE,
        outline=(*NYU_ULTRA_VIOLET, alpha),
        width=max(2, int(round(1.1 * SCALE))),
    )


def draw_3d_snake(
    img: Image.Image,
    shadow_layer: Image.Image,
    spine_pts: list[tuple[float, float]],
    pulse_ages: list[float],
) -> None:
    if len(spine_pts) < 3:
        return

    draw_sh = ImageDraw.Draw(shadow_layer)
    draw = ImageDraw.Draw(img)

    n = len(spine_pts)
    snake_hover = 6.2 * SCALE

    coords: list[tuple[float, float, float, tuple[int, int, int]]] = []
    for i in range(n):
        frac = i / max(1, n - 1)
        if frac < 0.06:
            r_scale = 0.82 + 0.24 * (frac / 0.06)
        elif frac < 0.14:
            r_scale = 1.06 - 0.06 * ((frac - 0.06) / 0.08)
        else:
            r_scale = 1.0 - 0.68 * ((frac - 0.14) / 0.86) ** 1.25
        radius = 5.4 * SCALE * r_scale

        cx, cy = cell_center_px(spine_pts[i][0], spine_pts[i][1])
        py = cy - snake_hover

        col = sample_snake_color(frac)
        pulse_boost = 0.0
        for p_age in pulse_ages:
            dist = abs(frac - p_age)
            if dist < 0.13:
                pulse_boost = max(pulse_boost, (1.0 - dist / 0.13) ** 2)
        if pulse_boost > 0.01:
            col = lerp_color(col, NYU_LIGHT_VIOLET_2, 0.58 * pulse_boost)

        coords.append((cx, py, radius, col))

    for i in range(n - 1, -1, -1):
        cx, py, rad, _ = coords[i]
        sx = cx + 2.4 * SCALE
        sy = py + snake_hover + 2.2 * SCALE
        draw_sh.ellipse([sx - rad, sy - rad * 0.88, sx + rad, sy + rad * 0.88], fill=(51, 6, 98, 32))

    for i in range(n - 1, -1, -1):
        cx, py, rad, col = coords[i]
        under = lerp_color(col, NYU_DEEP_VIOLET, 0.48)
        uy = py + 2.0 * SCALE
        draw.ellipse([cx - rad, uy - rad * 0.92, cx + rad, uy + rad * 0.92], fill=(*under, 255))

    for i in range(n - 1, -1, -1):
        cx, py, rad, col = coords[i]
        draw.ellipse([cx - rad, py - rad * 0.94, cx + rad, py + rad * 0.94], fill=(*col, 255))

    spec_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw_spec = ImageDraw.Draw(spec_layer)
    for i in range(n - 1, -1, -1):
        cx, py, rad, col = coords[i]
        hi = lerp_color(col, (255, 255, 255), 0.68)
        hr = rad * 0.36
        hx = cx - rad * 0.24
        hy = py - rad * 0.30
        draw_spec.ellipse([hx - hr, hy - hr * 0.80, hx + hr, hy + hr * 0.80], fill=(*hi, 130))
    img.alpha_composite(spec_layer)

    hx, hy, _, _ = coords[min(2, n - 1)]
    nx, ny, _, _ = coords[min(8, n - 1)]
    vx, vy = hx - nx, hy - ny
    vlen = math.hypot(vx, vy)
    ux, uy = (vx / vlen, vy / vlen) if vlen > 1e-6 else (1.0, 0.0)
    px_v, py_v = -uy, ux

    for side in (-1.0, 1.0):
        ex = hx + ux * (1.2 * SCALE) + px_v * side * (2.3 * SCALE)
        ey = hy + uy * (1.2 * SCALE) + py_v * side * (2.0 * SCALE)
        er = 1.05 * SCALE
        draw.ellipse([ex - er, ey - er, ex + er, ey + er], fill=(255, 255, 255, 250))


# ---------------------------------------------------------------------------
# High-Fidelity 256-Color GIF Optimization
# ---------------------------------------------------------------------------
def save_optimized_gif(frames_rgb: list[Image.Image], output_path: str, fps: int) -> None:
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    ffmpeg_bin = shutil.which("ffmpeg")
    if ffmpeg_bin:
        with tempfile.TemporaryDirectory(prefix="snake_gif_") as tmpdir:
            for idx, fr in enumerate(frames_rgb):
                fr.save(os.path.join(tmpdir, f"frame_{idx:04d}.png"))
            pal_path = os.path.join(tmpdir, "palette.png")
            subprocess.run(
                [
                    ffmpeg_bin, "-y", "-framerate", str(fps),
                    "-i", os.path.join(tmpdir, "frame_%04d.png"),
                    "-vf", "palettegen=max_colors=256:stats_mode=full",
                    pal_path,
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            subprocess.run(
                [
                    ffmpeg_bin, "-y", "-framerate", str(fps),
                    "-i", os.path.join(tmpdir, "frame_%04d.png"),
                    "-i", pal_path,
                    "-lavfi", "paletteuse=dither=none:diff_mode=rectangle",
                    "-loop", "0",
                    output_path,
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return

    sample = Image.new("RGB", (OUT_W, OUT_H * 2), BG_COLOR)
    sample.paste(frames_rgb[0], (0, 0))
    sample.paste(frames_rgb[len(frames_rgb) // 2], (0, OUT_H))
    pal = sample.quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    q_frames = [fr.quantize(palette=pal, dither=Image.Dither.NONE) for fr in frames_rgb]
    q_frames[0].save(
        output_path,
        save_all=True,
        append_images=q_frames[1:],
        duration=int(round(1000 / fps)),
        loop=0,
        optimize=True,
        disposal=2,
    )


def render_animation(grid: list[list[int]], output_path: str) -> None:
    waypoints = build_snake_path(grid)
    dense_path = resample_smooth_path(waypoints, samples_per_unit=10.0)

    n_glide_frames = 136
    n_regen_frames = 28
    total_frames = n_glide_frames + n_regen_frames

    eat_frame: dict[tuple[int, int], int] = {}
    eat_events: list[int] = []

    head_indices = [
        int(round((f / (n_glide_frames - 1)) * (len(dense_path) - 1)))
        for f in range(n_glide_frames)
    ]

    for f in range(n_glide_frames):
        idx_start = head_indices[f - 1] if f > 0 else 0
        idx_end = head_indices[f]
        for idx in range(idx_start, idx_end + 1):
            gx, gy = dense_path[idx]
            cc = int(round(gx))
            rr = int(round(gy))
            if 0 <= cc < COLS and 0 <= rr < ROWS and grid[rr][cc] > 0:
                if (cc, rr) not in eat_frame and math.hypot(gx - cc, gy - rr) < 0.65:
                    eat_frame[(cc, rr)] = f
                    eat_events.append(f)

    base_board = draw_base_board()
    frames_out: list[Image.Image] = []

    for f in range(total_frames):
        frame = base_board.copy()
        shadow_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw_sh = ImageDraw.Draw(shadow_layer)

        tile_elev: dict[tuple[int, int], float] = {}
        ripples: list[tuple[int, int, float]] = []

        for r in range(ROWS):
            for c in range(COLS):
                lvl = grid[r][c]
                if lvl <= 0:
                    continue
                if f < n_glide_frames:
                    ef = eat_frame.get((c, r))
                    if ef is None or f < ef:
                        elev = 1.0
                    else:
                        dt = (f - ef) / 5.0
                        elev = max(0.0, 1.0 - ease_out_cubic(dt))
                        if dt <= 1.6:
                            ripples.append((c, r, dt / 1.6))
                else:
                    rf = f - n_glide_frames
                    wave_start = (c / COLS) * (n_regen_frames * 0.55)
                    t_reg = (rf - wave_start) / (n_regen_frames * 0.42)
                    elev = ease_in_out_cubic(t_reg) if (c, r) in eat_frame else 1.0
                tile_elev[(c, r)] = elev

        tiles_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw_tiles = ImageDraw.Draw(tiles_layer)

        for r in range(ROWS):
            for c in range(COLS):
                lvl = grid[r][c]
                if lvl > 0:
                    draw_3d_tile(draw_tiles, draw_sh, c, r, lvl, tile_elev.get((c, r), 0.0))

        for c, r, age in ripples:
            draw_eat_ripple(draw_tiles, c, r, age)

        snake_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        if f < n_glide_frames:
            h_idx = head_indices[f]
            eaten_so_far = sum(1 for ef in eat_events if ef <= f)
            snake_len_cells = min(14.5, 5.5 + eaten_so_far * 0.075)
            n_spine_samples = int(snake_len_cells * 10)
            spine_pts = [dense_path[h_idx - s] for s in range(n_spine_samples) if (h_idx - s) >= 0]
            pulse_ages = [(f - ef) / 14.0 for ef in eat_events if 0 <= (f - ef) <= 14]
            draw_3d_snake(snake_layer, shadow_layer, spine_pts, pulse_ages)

        shadow_blurred = shadow_layer.filter(ImageFilter.GaussianBlur(radius=1.25 * SCALE))
        frame = Image.alpha_composite(frame, shadow_blurred)
        frame = Image.alpha_composite(frame, tiles_layer)
        frame = Image.alpha_composite(frame, snake_layer)

        out_rgb = frame.convert("RGB").resize((OUT_W, OUT_H), Image.Resampling.LANCZOS)
        out_rgb = out_rgb.filter(ImageFilter.UnsharpMask(radius=0.8, percent=55, threshold=2))
        frames_out.append(out_rgb)

    save_optimized_gif(frames_out, output_path, FPS)
    size_kb = os.path.getsize(output_path) / 1024.0
    print(f"Saved {output_path} ({len(frames_out)} frames, {OUT_W}x{OUT_H}, {size_kb:.1f} KB)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate a Retina-sharp 3D GitHub contribution snake GIF (NYU Edition).")
    parser.add_argument("--username", type=str, default="", help="GitHub username (requires GITHUB_TOKEN env var).")
    parser.add_argument("--output", type=str, default="github_snake_nyu_3d.gif", help="Output GIF file path.")
    parser.add_argument("--seed", type=int, default=2026, help="Random seed for demo contribution grid.")
    args = parser.parse_args()

    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if args.username and token:
        print(f"Fetching live GitHub contributions for @{args.username}...")
        grid = fetch_github_contributions(args.username, token)
    else:
        print("Using realistic demo contribution grid (pass --username and GITHUB_TOKEN for live data)...")
        grid = generate_demo_grid(seed=args.seed)

    render_animation(grid=grid, output_path=args.output)


if __name__ == "__main__":
    main()
