#!/usr/bin/env python3
"""v1.1.1 rework: sys_back config backplate.

v1.1.0 defect: cyan/white caption detection missed antialiased edge pixels —
cyan and dark fragments survive in the right-column caption zones. The fill
itself (noise-matched speckle) was fine, so the rework keeps the recipe but
widens detection to any pixel that is not the green speckle background.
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
from toolkit.editops import dilate_l_mask
from toolkit.textrender import FontBook, fit_font, text_position_for_center, draw_mask_text
from toolkit.nsalpha import load_alpha_jpeg
from render_wave1 import OUT, SRC, sha256
from render_wave3 import SYS_LEFT_LABELS, SYS_RIGHT_LABELS, SYS_SCALE_LABELS, SYS_HEADER, CYAN_CORE, CYAN_EDGE

ROOT = Path(__file__).resolve().parent
REPORT = ROOT / 'rework_sysback_report.json'
WHITE = (255, 255, 255)


def render_sys_back(book: FontBook) -> dict:
    asset = load_alpha_jpeg(SRC / 'sys_back.png', cells=1)
    cell = asset.cells[0]
    width, height = cell.size
    arr = np.asarray(cell.color.convert('RGB')).astype(np.int16)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    lum = arr.mean(axis=2)

    zone = np.zeros(arr.shape[:2], dtype=bool)
    zone[235:420, 40:790] = True
    zone[95:140, 520:680] = True

    # the background is uniform green speckle and the caption positions are
    # known rectangles — detection-based masking provably leaves antialias
    # ghosts in this texture (see CENSUS-1.1.1.md), so erase full rectangles.
    # the slider grooves and the vertical divider column are carved out.
    fm = np.zeros(arr.shape[:2], dtype=np.uint8)
    RECTS = [
        # left column label rows x45-170 y240-390
        (45, 240, 172, 392),
        # left value captions (window/fullscreen/ON/OFF) x180-395 y240-280
        (178, 240, 396, 284),
        # slider-end white captions slow/fast/mute/max x200-240 and x330-400 y296-392
        (196, 292, 240, 392),
        (330, 292, 400, 392),
        # right column label rows x415-580 y240-315
        (414, 240, 585, 318),
        # right column value captions x600-775 y240-315
        (598, 238, 780, 318),
        # space/esc labels x415-560 y335-385
        (414, 332, 568, 388),
        # space/esc values x575-770 y335-385
        (572, 332, 775, 388),
        # SYSTEM header x520-680 y95-140
        (515, 92, 685, 142),
    ]
    for (x0, y0, x1, y1) in RECTS:
        fm[y0:y1, x0:x1] = 255
    # carve out slider groove areas: x248-332 y296-392 (the dark groove bars)
    fm[292:392, 248:332] = 0
    # carve out the vertical divider line column
    fm[:, 406:413] = 0

    # noise-matched fill (same recipe as v1.1.0 — it was fine)
    arrf = np.asarray(cell.color.convert('RGB')).astype(np.float32)
    speckle = (arrf[:, :, 1] > arrf[:, :, 0]) & (arrf[:, :, 1] > 60) & (arrf[:, :, 1] < 200)
    # texture resampling fill: each masked pixel copies a random unmasked
    # speckle pixel from its local neighborhood — preserves the exact local
    # tone and noise character, so rectangle seams disappear.
    rng = np.random.default_rng(11)
    filled = arrf.copy()
    sel = fm > 0
    h, w = arrf.shape[:2]
    ys, xs = np.nonzero(sel)
    rad = 28
    for yy, xx in zip(ys, xs):
        x0 = max(0, xx - rad)
        x1 = min(w, xx + rad + 1)
        y0 = max(0, yy - rad)
        y1 = min(h, yy + rad + 1)
        sub_mask = sel[y0:y1, x0:x1]
        if sub_mask.all():
            # fallback: widen the donor window until unmasked donors exist
            x0 = max(0, xx - rad * 3)
            x1 = min(w, xx + rad * 3 + 1)
            y0 = max(0, yy - rad * 3)
            y1 = min(h, yy + rad * 3 + 1)
            sub_mask = sel[y0:y1, x0:x1]
        donor_avail = ~sub_mask
        if not donor_avail.any():
            continue
        # restrict donors to green-speckle pixels (g dominant) so art/logo
        # colors never leak into the fill
        sub_arr = arrf[y0:y1, x0:x1]
        sg = sub_arr[:, :, 1]
        sr = sub_arr[:, :, 0]
        sb = sub_arr[:, :, 2]
        greenish = (sg >= sr) & (sg >= sb) & ((sg - sr) > 8) & ((sg - sb) > 8) & (sb > 45) & (sg < 190)
        donor_avail &= greenish
        if not donor_avail.any():
            donor_avail = ~sub_mask & (sb > 45) & (sg < 190)
        dy, dx = np.nonzero(donor_avail)
        if not len(dy):
            continue
        pick = rng.integers(0, len(dy))
        filled[yy, xx] = arrf[y0 + dy[pick], x0 + dx[pick]]
    cell.color = Image.fromarray(np.clip(filled, 0, 255).astype(np.uint8), 'RGB')
    import cv2
    acur = np.array(cell.alpha)
    cell.alpha = Image.fromarray(cv2.inpaint(acur.copy(), fm, 4, cv2.INPAINT_TELEA), 'L')

    detail = {'labels': [], 'header': None, 'erased_pixels': int(sel.sum())}
    draw = ImageDraw.Draw(cell.color)

    def draw_label(text, x, cy, size_hint=16):
        font, size = fit_font(book, 'small_bold', text, max_width=175, max_height=20,
                              start_size=size_hint, min_size=9, stroke_width=1)
        bbox = draw.textbbox((0, 0), text, font=font, stroke_width=1)
        tx = x
        ty = int(round(cy - (bbox[1] + bbox[3]) / 2.0))
        draw.text((tx, ty), text, font=font, fill=CYAN_CORE, stroke_width=1, stroke_fill=CYAN_EDGE)
        draw_mask_text(cell.alpha, (tx, ty), text, font, outer_stroke=1, value=255)
        return {'text': text, 'xy': (tx, ty), 'size': size}

    for text, x, cy in SYS_LEFT_LABELS + SYS_RIGHT_LABELS + SYS_SCALE_LABELS:
        detail['labels'].append(draw_label(text, x, cy))

    text, cx, cy = SYS_HEADER
    font, size = fit_font(book, 'rounded_bold', text, max_width=140, max_height=34,
                          start_size=30, min_size=14, stroke_width=1)
    xy = text_position_for_center(font, text, cx, cy, 1)
    draw.text(xy, text, font=font, fill=WHITE, stroke_width=1, stroke_fill=(90, 200, 120))
    draw_mask_text(cell.alpha, xy, text, font, outer_stroke=1, value=255)
    detail['header'] = {'text': text, 'xy': xy, 'size': size}

    asset.save(OUT / 'sys_back.jpg')
    detail['recipe'] = 'v111-widened-detection-noise-fill'
    detail['output_sha256'] = sha256(OUT / 'sys_back.jpg')
    return detail


def main():
    book = FontBook()
    d = render_sys_back(book)
    print('sys_back done', d['output_sha256'][:12], 'erased', d['erased_pixels'])
    REPORT.write_text(json.dumps({'format': 'rework-sysback-v111', 'file': d}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())