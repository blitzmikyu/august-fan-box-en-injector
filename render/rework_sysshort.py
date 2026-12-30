#!/usr/bin/env python3
"""v1.1.1 rework: sys_short shortcut table.

v1.1.0 defects: (1) white-outlined glyphs only had their dark cores erased —
the white outlines survived as ghosts under every row; (2) the feature-list
subtitle under the header was never fully erased; (3) the noise fill was
tonally mismatched. Here we detect BOTH the dark ink and the white outline,
inpaint both channels with Telea, then add parchment-matched grain.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
import os as _os
def __windows_fonts_dir__():
    from pathlib import Path as _P
    if _os.name == 'nt':
        return _P(_os.environ.get('WINDIR', r'C:\Windows')) / 'Fonts'
    for cand in (_P('/mnt/c/Windows/Fonts'),):
        if cand.exists():
            return cand
    return _P('/mnt/c/Windows/Fonts')
def __font_path__(name):
    here = _os.path.dirname(_os.path.abspath(__file__))
    cands = [_os.path.join(here, 'fonts', name),
             _os.path.join(here, '..', 'fonts', name)]
    if _os.name == 'nt':
        cands.append(_os.path.join(_os.environ.get('WINDIR', r'C:\Windows'), 'Fonts', name))
    for extra in ('/mnt/c/Windows/Fonts', '/usr/share/fonts/truetype/dejavu',
                  '/usr/share/fonts/truetype/ubuntu', '/usr/share/fonts'):
        cands.append(_os.path.join(extra, name))
    for cand in cands:
        if _os.path.exists(cand):
            return cand
    raise SystemExit('required font not found: ' + name + ' — see README font notes')


sys.path.insert(0, str(Path(__file__).resolve().parent))
from toolkit.erasekit import dilate
from toolkit.textrender import FontBook, fit_font, text_position_for_center, draw_mask_text
from toolkit.nsalpha import load_alpha_jpeg
from render_wave1 import OUT, SRC, sha256
from render_wave3 import cv2_inpaint_both, ROWS_TOP, ROWS_BOTTOM_LEFT, ROWS_BOTTOM_RIGHT

ROOT = Path(__file__).resolve().parent
REPORT = ROOT / 'rework_sysshort_report.json'
WHITE = (255, 255, 255)


def erase_region(cell, arr_shape, x0, y0, x1, y1) -> np.ndarray:
    arr = np.asarray(cell.color.convert('RGB')).astype(np.int16)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    lum = arr.mean(axis=2)
    zone = np.zeros(arr.shape[:2], dtype=bool)
    zone[y0:y1, x0:x1] = True
    # dark ink cores
    ink = (lum < 95) & zone
    # white outlines: bright AND blue-channel high (parchment bright spots
    # are yellowish with low blue)
    white = (r > 195) & (g > 190) & (b > 150) & zone
    seed = ink | white
    if not seed.any():
        return np.zeros(arr.shape[:2], dtype=bool)
    # grow to swallow antialias transitions: absorb any pixel within radius 2
    # that is not clearly parchment-orange
    grown = dilate(seed, 2)
    parchment = (r > 120) & ((r - b) > 60) & ((r - g) > 30) & ((g - b) > 20)
    halo = grown & ~parchment & zone
    mask = dilate((seed | halo), 1) & zone
    fm = (mask * 255).astype(np.uint8)
    cv2_inpaint_both(cell, fm)
    return mask


def add_grain(cell, mask):
    """Add parchment-matched grain inside the inpainted mask pixels so the
    fill doesn't read as flat against the noisy parchment."""
    arr = np.asarray(cell.color.convert('RGB')).astype(np.float32)
    import cv2
    band = arr[535:590, 200:700]
    lum = band.mean(axis=2)
    k = np.ones((3, 3), np.float32) / 9.0
    sm = cv2.filter2D(lum, -1, k)
    grain = float((lum - sm).std()) * 0.7
    grain = max(2.5, min(8.0, grain))
    rng = np.random.default_rng(31)
    noise = rng.normal(0, grain, arr.shape)
    arr[mask] += noise[mask]
    cell.color = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), 'RGB')
    return grain


def render_sys_short(book: FontBook) -> dict:
    asset = load_alpha_jpeg(SRC / 'sys_short.png', cells=1)
    cell = asset.cells[0]
    width, height = cell.size
    detail = {'rows': [], 'erased': {}}

    # erase the three regions (same geometry as v1.1.0 — correct zones, the
    # detection was the problem)
    m1 = erase_region(cell, None, 40, 215, 795, 410)
    m2 = erase_region(cell, None, 40, 425, 795, 535)
    m3 = erase_region(cell, None, 400, 55, 775, 160)
    detail['erased']['top_rows'] = int(m1.sum())
    detail['erased']['bottom_rows'] = int(m2.sum())
    detail['erased']['header'] = int(m3.sum())
    allmask = m1 | m2 | m3

    grain = add_grain(cell, allmask)
    detail['grain_sigma'] = grain

    draw = ImageDraw.Draw(cell.color)
    dark_ink = (60, 40, 20)

    def draw_row(cy, key, desc, col):
        kf, ks = fit_font(book, 'small_bold', key, max_width=150, max_height=15,
                          start_size=13, min_size=8, stroke_width=0)
        kb = draw.textbbox((0, 0), key, font=kf)
        kty = int(round(cy - (kb[1] + kb[3]) / 2.0))
        ktx = 50 if col == 0 else 435
        draw.text((ktx, kty), key, font=kf, fill=dark_ink)
        draw_mask_text(cell.alpha, (ktx, kty), key, kf, outer_stroke=0, value=255)
        max_w = 420 if col == 0 else 235
        font, size = fit_font(book, 'small_regular', desc, max_width=max_w, max_height=15,
                              start_size=13, min_size=8, stroke_width=0)
        bbox = draw.textbbox((0, 0), desc, font=font)
        tx = 205 if col == 0 else 545
        ty = int(round(cy - (bbox[1] + bbox[3]) / 2.0))
        draw.text((tx, ty), desc, font=font, fill=dark_ink)
        draw_mask_text(cell.alpha, (tx, ty), desc, font, outer_stroke=0, value=255)
        return {'key': key, 'desc': desc, 'xy': (tx, ty)}

    for cy, key, desc, col in ROWS_TOP + ROWS_BOTTOM_LEFT + ROWS_BOTTOM_RIGHT:
        detail['rows'].append(draw_row(cy, key, desc, col))

    font, size = fit_font(book, 'rounded_bold', 'SHORTCUT KEY LIST', max_width=300, max_height=52,
                          start_size=30, min_size=14, stroke_width=1)
    xy = text_position_for_center(font, 'SHORTCUT KEY LIST', 535, 100, 1)
    draw.text(xy, 'SHORTCUT KEY LIST', font=font, fill=WHITE, stroke_width=1, stroke_fill=(150, 90, 30))
    draw_mask_text(cell.alpha, xy, 'SHORTCUT KEY LIST', font, outer_stroke=1, value=255)
    detail['header'] = {'xy': xy, 'size': size}

    asset.save(OUT / 'sys_short.jpg')
    detail['recipe'] = 'v111-ink+outline-erase-grain'
    detail['output_sha256'] = sha256(OUT / 'sys_short.jpg')
    return detail


def main():
    book = FontBook()
    d = render_sys_short(book)
    print('sys_short done', d['output_sha256'][:12], 'erased', d['erased'], 'grain', round(d['grain_sigma'], 2))
    REPORT.write_text(json.dumps({'format': 'rework-sysshort-v111', 'file': d}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())