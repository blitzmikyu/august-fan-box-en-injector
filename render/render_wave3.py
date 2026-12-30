#!/usr/bin/env python3
"""Wave 3: config backplate, shortcut table, mode chrome, ornate buttons,
quickmenu tooltips.

Clean rewrite after layout measurement.  Erasure strategy shared by the big
plates: cv2-inpaint the glyph pixels in BOTH the color and alpha channels
(the embedded alpha encodes Japanese silhouettes just as much as the color
channel does), then typeset the English replacement with fresh alpha
coverage.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from toolkit.editops import dilate_l_mask, inpaint_diffusion
from toolkit.nsalpha import load_alpha_jpeg
from toolkit.textrender import (
    FontBook,
    draw_mask_text,
    fit_font,
    text_position_for_center,
    text_size,
)
from render_wave1 import OUT, QA, SRC, sha256, write_preview_sheet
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


ROOT = Path(__file__).resolve().parent
REPORT = ROOT / 'wave3_render_report.json'

WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
CYAN_CORE = (0, 160, 255)
CYAN_EDGE = (120, 203, 255)


def cv2_inpaint_both(cell, mask_full: np.ndarray) -> None:
    """Inpaint color + alpha channels of an alpha cell through one mask."""
    import cv2
    rgb = np.asarray(cell.color.convert('RGB'))
    cell.color = Image.fromarray(
        cv2.inpaint(rgb[:, :, ::-1].copy(), mask_full, 4, cv2.INPAINT_TELEA)[:, :, ::-1])
    acur = np.array(cell.alpha)
    cell.alpha = Image.fromarray(cv2.inpaint(acur.copy(), mask_full, 4, cv2.INPAINT_TELEA), 'L')


# ------------------------------------------------------------- sys_back ----

# left column setting labels, measured on the baked original
SYS_LEFT_LABELS = [
    ('Screen mode', 58, 250),
    ('Auto mode', 58, 268),
    ('Text speed', 58, 300),
    ('Auto speed', 58, 320),
    ('BGM volume', 58, 340),
    ('Voice volume', 58, 360),
    ('SE volume', 58, 380),
]
SYS_RIGHT_LABELS = [
    ('Skip read text', 418, 250),
    ('Click voice cut', 418, 268),
    ('Screen transitions', 418, 286),
    ('Auto after choices', 418, 304),
    ('Space key', 418, 345),
    ('ESC key', 418, 363),
]
SYS_SCALE_LABELS = [
    ('Slow', 208, 300), ('Fast', 340, 300),
    ('Slow', 208, 320), ('Fast', 340, 320),
    ('Mute', 208, 340), ('Max', 340, 340),
    ('Mute', 208, 360), ('Max', 340, 360),
    ('Mute', 208, 380), ('Max', 340, 380),
]
SYS_HEADER = ('SYSTEM', 592, 115)


def render_sys_back(source: Path, output: Path, book: FontBook) -> dict:
    """Config backplate: erase baked cyan/white labels, typeset English.

    The August Fan Box logotype at top-left is franchise identity art and is
    preserved exactly; the slider groove graphics are untouched.  Only the
    text glyphs are inpainted out of both channels.
    """
    asset = load_alpha_jpeg(source, cells=1)
    cell = asset.cells[0]
    width, height = cell.size
    arr = np.asarray(cell.color.convert('RGB')).astype(np.int16)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]

    # cyan label glyphs + white scale captions, restricted to the settings
    # area and the SYSTEM header zone so the logo art is never touched.
    cyan = (b > 120) & (g > 80) & (r < 150) & (b - r > 40)
    white = (r > 195) & (g > 195) & (b > 195)
    glyph = cyan | white
    zone = np.zeros(arr.shape[:2], dtype=bool)
    zone[235:420, 40:790] = True
    zone[95:140, 520:680] = True
    mask = dilate_l_mask(Image.fromarray(((glyph & zone) * 255).astype(np.uint8), 'L'), radius=2)
    fm = np.asarray(mask)
    # the green speckle texture is uniform noise, so a noise-matched fill
    # beats diffusion inpainting here: inpainting pulled dark shadow tones
    # across the merged caption zones and left visible blobs.  alpha channel
    # still inpaints through the mask so glyph silhouettes cannot ghost.
    import cv2
    arrf = np.asarray(cell.color.convert('RGB')).astype(np.float32)
    speckle = (arrf[:, :, 1] > arrf[:, :, 0]) & (arrf[:, :, 1] > 60) & (arrf[:, :, 1] < 200)
    base = arrf[speckle] if speckle.any() else arrf.reshape(-1, 3)
    med = np.median(base.reshape(-1, 3), axis=0)
    std = max(4.0, float(base.std(axis=0).mean()) * 0.8)
    rng = np.random.default_rng(11)
    noise = rng.normal(0, std, arrf.shape)
    filled = arrf.copy()
    sel = fm > 0
    filled[sel] = med + noise[sel]
    # gentle feather at the mask rim
    rim = (np.asarray(dilate_l_mask(Image.fromarray(fm, 'L'), radius=1)) > 0) & ~sel
    if rim.any():
        filled[rim] = arrf[rim] * 0.45 + (med + noise[rim]) * 0.55
    cell.color = Image.fromarray(np.clip(filled, 0, 255).astype(np.uint8), 'RGB')
    acur = np.array(cell.alpha)
    cell.alpha = Image.fromarray(cv2.inpaint(acur.copy(), fm, 4, cv2.INPAINT_TELEA), 'L')

    draw = ImageDraw.Draw(cell.color)
    detail = {'labels': [], 'header': None}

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

    asset.save(output)
    detail['recipe'] = 'config-backplate-cyan-labels'
    return detail


# ------------------------------------------------------------ sys_short ----

ROWS_TOP = [
    (230, 'Enter', 'advance text / confirm choices', 0),
    (250, 'Space', 'mouse left/right button (configurable)', 0),
    (271, 'ESC', 'minimize / mouse right button (configurable)', 0),
    (292, 'Ctrl', 'hold to skip, ignoring read state', 0),
    (312, 'Insert', 'show shortcut list (same as F12)', 0),
    (333, 'PageUp', 'text replay mode, page forward in replay', 0),
    (354, 'PageDown', 'page back in text replay', 0),
    (375, 'Cursor keys', 'select choice items with up/down', 0),
    (395, 'Mouse wheel', 'use in text replay mode', 0),
]
ROWS_BOTTOM_LEFT = [
    (437, 'F1', 'open system settings', 0),
    (458, 'F2', 'open save screen', 0),
    (479, 'F3', 'open load screen', 0),
    (500, 'F4', 'voice replay', 0),
    (520, 'F5', 'auto mode ON/OFF', 0),
]
ROWS_BOTTOM_RIGHT = [
    (438, 'F6', 'hide message window', 1),
    (459, 'F7', 'switch screen mode', 1),
    (480, 'F8', 'start skip mode', 1),
    (500, 'F9', 'quick save', 1),
    (521, 'F12', 'show shortcut list', 1),
]


def render_sys_short(source: Path, output: Path, book: FontBook) -> dict:
    """Shortcut table on parchment: inpaint glyphs in both channels, retypeset.

    Color detection: near-black glyph cores on orange parchment.  The
    parchment is noisy, so tiny halo residue is accepted and documented;
    the alpha-channel inpaint removes the silhouette ghosts that dominate
    the perceived artifact.
    """
    asset = load_alpha_jpeg(source, cells=1)
    cell = asset.cells[0]
    width, height = cell.size
    detail = {'rows': []}

    def erase_region(x0, y0, x1, y1):
        import cv2
        arr_now = np.asarray(cell.color.convert('RGB')).astype(np.int16)
        sub = arr_now[y0:y1, x0:x1]
        r, g, b = sub[:, :, 0], sub[:, :, 1], sub[:, :, 2]
        dark = (r < 115) & (g < 100) & (b < 90)
        white = (r > 215) & (g > 215) & (b > 215)
        combined_dark = dark | white if (y1 < 160) else dark
        if not combined_dark.any():
            return
        m = dilate_l_mask(Image.fromarray((combined_dark * 255).astype(np.uint8), 'L'), radius=2)
        # swallow the white antialias halo: non-parchment pixels inside the
        # dilated glyph zone (parchment is strongly orange; halo whites are not)
        zone = np.asarray(dilate_l_mask(m, radius=3)) > 0
        zonefull = np.zeros(arr_now.shape[:2], dtype=bool)
        zonefull[y0:y1, x0:x1] = zone
        rr = arr_now[:, :, 0].astype(np.int16)
        gg = arr_now[:, :, 1].astype(np.int16)
        bb = arr_now[:, :, 2].astype(np.int16)
        parchment_px = (rr > 120) & ((rr - bb) > 40) & ((rr - gg) > 15) & ((gg - bb) > 5)
        halo = zonefull & ~parchment_px
        combined = np.zeros(arr_now.shape[:2], dtype=bool)
        combined[y0:y1, x0:x1] = np.asarray(m) > 0
        combined |= halo
        fm = (combined * 255).astype(np.uint8)
        # noise-matched parchment fill: the texture is fine random noise, so
        # filling glyph pixels with median+noise avoids the washed blotches
        # diffusion inpainting leaves around dense caption rows.
        arrf = np.asarray(cell.color.convert('RGB')).astype(np.float32)
        parchment = (arrf[:, :, 0] > 130) & ((arrf[:, :, 0] - arrf[:, :, 2]) > 35)
        base = arrf[parchment]
        if not len(base):
            base = arrf.reshape(-1, 3)
        med = np.median(base.reshape(-1, 3), axis=0)
        std = max(4.0, float(base.std(axis=0).mean()) * 0.8)
        rng = np.random.default_rng(23)
        noise = rng.normal(0, std, arrf.shape)
        filled = arrf.copy()
        sel = fm > 0
        filled[sel] = med + noise[sel]
        cell.color = Image.fromarray(np.clip(filled, 0, 255).astype(np.uint8), 'RGB')
        acur = np.array(cell.alpha)
        cell.alpha = Image.fromarray(cv2.inpaint(acur.copy(), fm, 4, cv2.INPAINT_TELEA), 'L')

    erase_region(40, 215, 795, 410)
    erase_region(40, 425, 795, 535)
    erase_region(400, 60, 770, 150)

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

    asset.save(output)
    detail['recipe'] = 'shortcut-table-retypeset'
    return detail


# ---------------------------------------------------------- mode headers ----

def render_mode_header(source: Path, output: Path, header_text, erase_rect, center, book,
                       fill=(255, 255, 255), stroke=(200, 60, 120), recipe='mode-header',
                       alpha_cells=None) -> dict:
    """Header retitle for mem_back/kai_back/save_back style plates."""
    src = Image.open(source).convert('RGB')
    arr = np.asarray(src).astype(np.int16)
    x0, y0, x1, y1 = erase_rect
    sub = arr[y0:y1, x0:x1]
    r, g, b = sub[:, :, 0], sub[:, :, 1], sub[:, :, 2]
    bright = (r > 170) & (b > 130) & (r - g > 40)
    cyan = (b > 130) & (g > 90) & (r < 160) & (b - r > 30)
    white = (r > 195) & (g > 195) & (b > 195)
    glyph = bright | cyan | white
    if glyph.any():
        m = dilate_l_mask(Image.fromarray((glyph * 255).astype(np.uint8), 'L'), radius=2)
        full = Image.new('L', src.size, 0)
        full.paste(m, (x0, y0))
        src = inpaint_diffusion(src, full, smooth_passes=2)
    draw = ImageDraw.Draw(src)
    font, size = fit_font(book, 'rounded_bold', header_text, max_width=(x1 - x0) - 10,
                          max_height=(y1 - y0) - 4, start_size=26, min_size=11, stroke_width=2)
    xy = text_position_for_center(font, header_text, center[0], center[1], 2)
    draw.text((xy[0] + 1, xy[1] + 2), header_text, font=font, fill=(80, 60, 90), stroke_width=2, stroke_fill=(80, 60, 90))
    draw.text(xy, header_text, font=font, fill=fill, stroke_width=2, stroke_fill=stroke)
    output.parent.mkdir(parents=True, exist_ok=True)
    src.save(output, format='JPEG', quality=95, subsampling=0, optimize=True)
    return {'recipe': recipe, 'text': header_text, 'xy': xy, 'size': size}


def render_alpha_header(source: Path, output: Path, header_text, erase_rect, center, book,
                        fill=(255, 255, 255), stroke=(200, 60, 120), recipe='alpha-mode-header') -> dict:
    """Same retitle for alpha-paired plates (kai_back/save_back), both channels."""
    asset = load_alpha_jpeg(source, cells=1)
    cell = asset.cells[0]
    arr = np.asarray(cell.color.convert('RGB')).astype(np.int16)
    x0, y0, x1, y1 = erase_rect
    sub = arr[y0:y1, x0:x1]
    r, g, b = sub[:, :, 0], sub[:, :, 1], sub[:, :, 2]
    bright = (r > 170) & (b > 130) & (r - g > 40)
    cyan = (b > 130) & (g > 90) & (r < 160) & (b - r > 30)
    white = (r > 195) & (g > 195) & (b > 195)
    green = (g > 110) & (g - r > 10) & (g - b > 10) & (r < 190)
    glyph = bright | cyan | white | green
    if glyph.any():
        m = dilate_l_mask(Image.fromarray((glyph * 255).astype(np.uint8), 'L'), radius=2)
        fm = np.zeros(arr.shape[:2], dtype=np.uint8)
        fm[y0:y1, x0:x1] = np.asarray(m)
        cv2_inpaint_both(cell, fm)
    draw = ImageDraw.Draw(cell.color)
    font, size = fit_font(book, 'rounded_bold', header_text, max_width=(x1 - x0) - 10,
                          max_height=(y1 - y0) - 4, start_size=26, min_size=11, stroke_width=2)
    xy = text_position_for_center(font, header_text, center[0], center[1], 2)
    draw.text((xy[0] + 1, xy[1] + 2), header_text, font=font, fill=(80, 60, 90), stroke_width=2, stroke_fill=(80, 60, 90))
    draw.text(xy, header_text, font=font, fill=fill, stroke_width=2, stroke_fill=stroke)
    draw_mask_text(cell.alpha, (xy[0] + 1, xy[1] + 2), header_text, font, outer_stroke=2, value=255)
    draw_mask_text(cell.alpha, xy, header_text, font, outer_stroke=2, value=255)
    asset.save(output)
    return {'recipe': recipe, 'text': header_text, 'xy': xy, 'size': size}


def render_save_plate(source: Path, output: Path, header: str, book: FontBook) -> dict:
    """Save/load plate: retitle the SAVE/LOAD header + the quicksave caption."""
    asset = load_alpha_jpeg(source, cells=1)
    cell = asset.cells[0]
    arr = np.asarray(cell.color.convert('RGB')).astype(np.int16)

    def erase(rect):
        x0, y0, x1, y1 = rect
        sub = arr[y0:y1, x0:x1]
        r, g, b = sub[:, :, 0], sub[:, :, 1], sub[:, :, 2]
        bright = (r > 170) & (b > 130) & (r - g > 40)
        white = (r > 195) & (g > 195) & (b > 195)
        glyph = bright | white
        if not glyph.any():
            return
        m = dilate_l_mask(Image.fromarray((glyph * 255).astype(np.uint8), 'L'), radius=2)
        fm = np.zeros(arr.shape[:2], dtype=np.uint8)
        fm[y0:y1, x0:x1] = np.asarray(m)
        cv2_inpaint_both(cell, fm)

    erase((510, 60, 690, 135))   # save/load header
    erase((55, 432, 340, 472))   # quicksave-data caption

    draw = ImageDraw.Draw(cell.color)
    detail = {'texts': []}

    def draw_caption(text, center, stroke):
        font, size = fit_font(book, 'rounded_bold', text, max_width=250,
                              max_height=30, start_size=24, min_size=10, stroke_width=2)
        xy = text_position_for_center(font, text, center[0], center[1], 2)
        draw.text((xy[0] + 1, xy[1] + 2), text, font=font, fill=(80, 60, 90), stroke_width=2, stroke_fill=(80, 60, 90))
        draw.text(xy, text, font=font, fill=(255, 255, 255), stroke_width=2, stroke_fill=stroke)
        draw_mask_text(cell.alpha, (xy[0] + 1, xy[1] + 2), text, font, outer_stroke=2, value=255)
        draw_mask_text(cell.alpha, xy, text, font, outer_stroke=2, value=255)
        return {'text': text, 'xy': xy, 'size': size}

    detail['texts'].append(draw_caption(header, (590, 97), (200, 60, 120)))
    detail['texts'].append(draw_caption('QUICK SAVE DATA', (187, 452), (200, 60, 120)))
    asset.save(output)
    detail['recipe'] = 'save-plate-header-quicksave'
    return detail


# ----------------------------------------------------------------- fuki ----

def render_fuki(source: Path, output: Path, text: str, book: FontBook) -> dict:
    """Quickmenu tooltip bubble: erase japanese caption, typeset english."""
    asset = load_alpha_jpeg(source, cells=1)
    cell = asset.cells[0]
    width, height = cell.size
    arr = np.asarray(cell.color.convert('RGB')).astype(np.int16)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    dark = (r < 130) & (g < 140) & (b < 170) & (b >= r)
    if dark.any():
        m = dilate_l_mask(Image.fromarray((dark * 255).astype(np.uint8), 'L'), radius=1)
        fm = np.asarray(m)
        cv2_inpaint_both(cell, fm)
    font, size = fit_font(book, 'small_bold', text, max_width=width - 30,
                          max_height=height - 12, start_size=15, min_size=8, stroke_width=0)
    xy = text_position_for_center(font, text, width / 2, height / 2 - 2, 0)
    ink = (40, 70, 100)
    ImageDraw.Draw(cell.color).text(xy, text, font=font, fill=ink)
    draw_mask_text(cell.alpha, xy, text, font, outer_stroke=0, value=255)
    asset.save(output)
    return {'recipe': 'quickmenu-tooltip', 'text': text, 'size': size}


# --------------------------------------------------------------- ornate ----

def render_ornate_button(source: Path, output: Path, text: str, book: FontBook) -> dict:
    """Gold ornamental buttons: erase brushwork caption, retypeset serif gold."""
    asset = load_alpha_jpeg(source, cells=2)
    size = 0
    for index, cell in enumerate(asset.cells):
        width, height = cell.size
        arr = np.asarray(cell.color.convert('RGB')).astype(np.int16)
        r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
        gold = (r > 150) & (g > 100) & (b < 130) & (r - b > 60)
        white = (r > 190) & (g > 180) & (b > 150)
        glyph = gold | white
        if glyph.any():
            m = dilate_l_mask(Image.fromarray((glyph * 255).astype(np.uint8), 'L'), radius=1)
            fm = np.asarray(m)
            cv2_inpaint_both(cell, fm)
        font, size = fit_font(book, 'serif_bold', text, max_width=width - 16,
                              max_height=height - 22, start_size=20, min_size=9, stroke_width=0)
        xy = text_position_for_center(font, text, width / 2, height / 2 - 1, 0)
        gold_fill = (255, 228, 150) if index == 0 else (255, 200, 90)
        draw = ImageDraw.Draw(cell.color)
        draw.text((xy[0] + 1, xy[1] + 1), text, font=font, fill=(60, 30, 0))
        draw.text(xy, text, font=font, fill=gold_fill)
        draw_mask_text(cell.alpha, (xy[0] + 1, xy[1] + 1), text, font, outer_stroke=0, value=255)
        draw_mask_text(cell.alpha, xy, text, font, outer_stroke=0, value=255)
    asset.save(output)
    return {'recipe': 'ornate-gold-button-restyle', 'text': text, 'size': size}


FUKI_TEXT = {
    'window_fuki_au1.jpg': 'Start auto mode',
    'window_fuki_au2.jpg': 'Stop auto mode',
    'window_fuki_kai.jpg': 'Text replay',
    'window_fuki_sen.jpg': 'Back to previous choice',
    'window_fuki_skp.jpg': 'Skip mode',
    'window_fuki_sys.jpg': 'Open system settings',
}

ORNATE = {
    'sys_btn_gameend.jpg': 'QUIT GAME',
    'sys_btn_returngame.jpg': 'RETURN TO GAME',
    'sys_btn_returntitle.jpg': 'RETURN TO TITLE',
    'kai_game.jpg': 'RETURN TO GAME',
}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    QA.mkdir(parents=True, exist_ok=True)
    book = FontBook()
    report = {'format': 'august-fan-box-wave3-render-report-v1', 'files': {}}
    files = report['files']

    def finish(filename, detail, output):
        detail['output_sha256'] = sha256(output)
        detail['output_size'] = output.stat().st_size
        files[filename] = detail

    detail = render_sys_back(SRC / 'sys_back.png', OUT / 'sys_back.jpg', book)
    finish('sys_back.jpg', detail, OUT / 'sys_back.jpg')

    detail = render_sys_short(SRC / 'sys_short.png', OUT / 'sys_short.jpg', book)
    finish('sys_short.jpg', detail, OUT / 'sys_short.jpg')

    # mem_back is an opaque full-screen bg (no alpha)
    detail = render_mode_header(SRC / 'mem_back.png', OUT / 'mem_back.jpg', 'SCENE REPLAY',
                                (10, 5, 300, 40), (130, 22), book)
    finish('mem_back.jpg', detail, OUT / 'mem_back.jpg')

    # kai_back / save_back are alpha-paired plates; positions measured on the
    # baked originals (kb_top/sb_top/sb_bot crop evidence in the lane notes)
    detail = render_alpha_header(SRC / 'kai_back.png', OUT / 'kai_back.jpg', 'TEXT REPLAY',
                                 (605, 60, 755, 150), (680, 105), book,
                                 fill=(255, 255, 255), stroke=(60, 160, 90))
    finish('kai_back.jpg', detail, OUT / 'kai_back.jpg')

    # save plates carry TWO captions each: the SAVE/LOAD header and the
    # quicksave-data caption — one combined pass per plate.
    for fname, header in (('save_back.png', 'SAVE'), ('save_back_load.png', 'LOAD')):
        outname = fname.replace('.png', '.jpg')
        detail = render_save_plate(SRC / fname, OUT / outname, header, book)
        finish(outname, detail, OUT / outname)

    for filename, text in FUKI_TEXT.items():
        detail = render_fuki(SRC / filename.replace('.jpg', '.png'), OUT / filename, text, book)
        finish(filename, detail, OUT / filename)

    for filename, text in ORNATE.items():
        detail = render_ornate_button(SRC / filename.replace('.jpg', '.png'), OUT / filename, text, book)
        finish(filename, detail, OUT / filename)

    report['file_count'] = len(files)
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'rendered {report["file_count"]} wave3 files')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())