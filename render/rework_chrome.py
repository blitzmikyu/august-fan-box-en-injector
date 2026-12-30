#!/usr/bin/env python3
"""v1.1.1 rework module 2: save plates, ornate gold buttons, quickmenu fuki,
kai_back — the alpha-paired chrome with erasure-quality defects.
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
from toolkit.erasekit import dilate, inpaint_rgb, inpaint_alpha
from toolkit.textrender import FontBook, fit_font, text_position_for_center, text_size, draw_mask_text
from toolkit.nsalpha import load_alpha_jpeg
from render_wave1 import OUT, SRC, sha256
from render_wave3 import cv2_inpaint_both

ROOT = Path(__file__).resolve().parent
REPORT = ROOT / 'rework_chrome_report.json'

WHITE = (255, 255, 255)
BLACK = (0, 0, 0)


# ------------------------------------------------------------ save plates ----

def pop_maroon(draw, alpha, text, cx, cy, max_w, max_h, book, start=24):
    """Maroon-fill white-outline pop text — the save plate design language."""
    font, size = fit_font(book, 'rounded_bold', text, max_width=max_w, max_height=max_h,
                          start_size=start, min_size=10, stroke_width=2)
    xy = text_position_for_center(font, text, cx, cy, 2)
    maroon = (140, 30, 40)
    draw.text((xy[0] + 1, xy[1] + 2), text, font=font, fill=(60, 20, 30), stroke_width=2, stroke_fill=(60, 20, 30))
    draw.text(xy, text, font=font, fill=maroon, stroke_width=2, stroke_fill=WHITE)
    draw_mask_text(alpha, (xy[0] + 1, xy[1] + 2), text, font, outer_stroke=2, value=255)
    draw_mask_text(alpha, xy, text, font, outer_stroke=2, value=255)
    return {'text': text, 'xy': xy, 'size': size}


def render_save_plate(fname: str, header: str, book: FontBook) -> dict:
    """Erase header glyphs + quicksave caption precisely, keep the ornament
    circles intact, retypeset in the original maroon/white design."""
    asset = load_alpha_jpeg(SRC / fname, cells=1)
    cell = asset.cells[0]
    arr = np.asarray(cell.color.convert('RGB')).astype(np.int16)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    lum = arr.mean(axis=2)

    # the captions are white-outlined: detect the WHITE outline (high bright)
    # and the maroon fill (dark red), restricted to tight caption zones that
    # exclude the ornament circles.
    white = (r > 215) & (g > 215) & (b > 215)
    maroon = (r > 90) & (r < 190) & (g < 80) & (b < 90) & ((r - g) > 60)

    def erase_zone(x0, y0, x1, y1):
        zone = np.zeros(arr.shape[:2], dtype=bool)
        zone[y0:y1, x0:x1] = True
        m = (white | maroon) & zone
        if not m.any():
            return 0
        md = dilate(m, 2)
        fm = (md * 255).astype(np.uint8)
        cv2_inpaint_both(cell, fm)
        return int(md.sum())

    detail = {'texts': []}
    # header caption save/load: between the circles. measured x585-705
    # y55-130 — wide enough to catch the outline but never the circles.
    detail['erased_header'] = erase_zone(583, 52, 707, 132)
    # quicksave caption x55-345 y425-470
    detail['erased_quick'] = erase_zone(50, 424, 350, 474)

    draw = ImageDraw.Draw(cell.color)
    # typeset header centered between the circles (circles x543-583 / 706-746)
    detail['texts'].append(pop_maroon(draw, cell.alpha, header, 644, 92, 118, 40, book, start=26))
    detail['texts'].append(pop_maroon(draw, cell.alpha, 'QUICK SAVE DATA', 187, 449, 280, 30, book, start=22))

    outname = fname.replace('.png', '.jpg')
    asset.save(OUT / outname)
    detail['recipe'] = 'v111-saveplate-precise-erase-retype'
    detail['output_sha256'] = sha256(OUT / outname)
    return detail


# ------------------------------------------------------------ ornate --------

ORNATE = {
    'sys_btn_gameend.jpg': ('QUIT', 'GAME'),
    'sys_btn_returngame.jpg': ('RETURN', 'TO GAME'),
    'sys_btn_returntitle.jpg': ('RETURN', 'TO TITLE'),
    'kai_game.jpg': ('RETURN', 'TO GAME'),
}


def render_ornate_button(source: Path, output: Path, lines: tuple, book: FontBook) -> dict:
    """Erase ONLY the white brushwork caption; preserve the gold frame.

    The frame is gold (b<140); the brushwork is white/near-white (b>150 and
    all channels high). Detection excludes gold by the blue channel.
    Typeset as two centered lines — the original brushwork layout is two
    lines, and single-line English cannot fit the narrow shield.
    """
    asset = load_alpha_jpeg(source, cells=2)
    size = 0
    for index, cell in enumerate(asset.cells):
        width, height = cell.size
        arr = np.asarray(cell.color.convert('RGB')).astype(np.int16)
        r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
        lum = arr.mean(axis=2)
        # white brushwork: bright and NOT gold — gold has low blue, white has
        # high everything. also catch the light-gray shadow of the brushwork.
        white = (r > 185) & (g > 185) & (b > 150) & (lum > 175)
        m = white
        if m.any():
            md = dilate(m, 1)
            fm = (md * 255).astype(np.uint8)
            import cv2
            rgb = np.asarray(cell.color.convert('RGB'))
            cell.color = Image.fromarray(
                cv2.inpaint(rgb[:, :, ::-1].copy(), fm, 4, cv2.INPAINT_NS)[:, :, ::-1])
            acur = np.array(cell.alpha)
            cell.alpha = Image.fromarray(cv2.inpaint(acur.copy(), fm, 4, cv2.INPAINT_TELEA), 'L')
        # two-line centered layout inside the shield interior, dark outline
        # for readability against the gold filigree.
        longest = max(lines, key=len)
        font, size = fit_font(book, 'serif_bold', longest, max_width=width - 20,
                              max_height=(height - 34) // 2, start_size=15, min_size=8, stroke_width=1)
        gold_fill = (255, 228, 150) if index == 0 else (255, 200, 90)
        dark = (70, 35, 5)
        draw = ImageDraw.Draw(cell.color)
        line_h = text_size(font, longest, 1)[1] + 1
        total = line_h * len(lines)
        y = height / 2 - total / 2 - 1
        for line in lines:
            xy = text_position_for_center(font, line, width / 2, y + line_h / 2, 1)
            draw.text((xy[0] + 1, xy[1] + 1), line, font=font, fill=(40, 20, 0), stroke_width=1, stroke_fill=(40, 20, 0))
            draw.text(xy, line, font=font, fill=gold_fill, stroke_width=1, stroke_fill=dark)
            draw_mask_text(cell.alpha, (xy[0] + 1, xy[1] + 1), line, font, outer_stroke=1, value=255)
            draw_mask_text(cell.alpha, xy, line, font, outer_stroke=1, value=255)
            y += line_h
    asset.save(output)
    return {'recipe': 'v111-ornate-preserve-frame', 'text': lines, 'size': size,
            'output_sha256': sha256(output)}


# ------------------------------------------------------------ fuki ----------

FUKI_TEXT = {
    'window_fuki_au1.jpg': 'Start auto mode',
    'window_fuki_au2.jpg': 'Stop auto mode',
    'window_fuki_kai.jpg': 'Text replay',
    'window_fuki_sen.jpg': 'Back to previous choice',
    'window_fuki_skp.jpg': 'Skip mode',
    'window_fuki_sys.jpg': 'Open system settings',
}


def render_fuki(source: Path, output: Path, text: str, book: FontBook) -> dict:
    """Quickmenu tooltip: complete glyph erasure in both channels.

    The captions are dark teal-gray on pale cyan. v1.1.0 missed antialiased
    edges; here we detect by local darkness relative to the bright bubble
    background, which catches all edge pixels, then dilate minimally.
    """
    asset = load_alpha_jpeg(source, cells=1)
    cell = asset.cells[0]
    width, height = cell.size
    arr = np.asarray(cell.color.convert('RGB')).astype(np.int16)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    lum = arr.mean(axis=2)
    # glyph pixels: notably darker than the bright bubble interior (lum 190+).
    # dark-only gating is safe because the bubble body is bright and the
    # tail/outline is outside the text band; au2's ink is brown on peach, so
    # no hue condition — catch every dark pixel, then dilate minimally.
    dark = lum < 172
    # restrict to the central text band so the bubble outline/tail survive:
    # the captions are vertically centered with ~6px margin
    band = np.zeros_like(dark)
    band[4:height - 4, 6:width - 6] = True
    dark = dark & band
    if dark.any():
        m = dilate(dark, 1)
        fm = (m * 255).astype(np.uint8)
        cv2_inpaint_both(cell, fm)
    font, size = fit_font(book, 'small_bold', text, max_width=width - 30,
                          max_height=height - 12, start_size=15, min_size=8, stroke_width=0)
    xy = text_position_for_center(font, text, width / 2, height / 2 - 2, 0)
    ink = (40, 70, 100)
    ImageDraw.Draw(cell.color).text(xy, text, font=font, fill=ink)
    draw_mask_text(cell.alpha, xy, text, font, outer_stroke=0, value=255)
    asset.save(output)
    return {'recipe': 'v111-fuki-complete-erase', 'text': text, 'size': size,
            'output_sha256': sha256(output)}


# ------------------------------------------------------------ kai_back ------

def render_kai_back(book: FontBook) -> dict:
    """TEXT REPLAY plate: erase the original header fully (the v1.1.0 smudge
    came from diffusion-inpainting the wide rect), retypeset green."""
    asset = load_alpha_jpeg(SRC / 'kai_back.png', cells=1)
    cell = asset.cells[0]
    arr = np.asarray(cell.color.convert('RGB')).astype(np.int16)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    # the text-replay header: white fill + green outline pop — erase rect
    # measured on the original x605-755 y60-150 (same geometry as v1.1.0)
    x0, y0, x1, y1 = 595, 50, 770, 160
    sub_zone = np.zeros(arr.shape[:2], dtype=bool)
    sub_zone[y0:y1, x0:x1] = True
    white = (r > 195) & (g > 195) & (b > 195)
    green = (g > 100) & (g - r > 5) & (g - b > 5)
    violet = (b > 120) & (r > 90) & (g < 110) & ((b - g) > 30)
    glyph = (white | green | violet) & sub_zone
    if glyph.any():
        m = dilate(glyph, 2)
        fm = (m * 255).astype(np.uint8)
        cv2_inpaint_both(cell, fm)
    draw = ImageDraw.Draw(cell.color)
    text = 'TEXT REPLAY'
    font, size = fit_font(book, 'rounded_bold', text, max_width=145, max_height=90,
                          start_size=24, min_size=11, stroke_width=2)
    xy = text_position_for_center(font, text, 680, 105, 2)
    draw.text((xy[0] + 1, xy[1] + 2), text, font=font, fill=(80, 60, 90), stroke_width=2, stroke_fill=(80, 60, 90))
    draw.text(xy, text, font=font, fill=(255, 255, 255), stroke_width=2, stroke_fill=(60, 160, 90))
    draw_mask_text(cell.alpha, (xy[0] + 1, xy[1] + 2), text, font, outer_stroke=2, value=255)
    draw_mask_text(cell.alpha, xy, text, font, outer_stroke=2, value=255)
    asset.save(OUT / 'kai_back.jpg')
    return {'recipe': 'v111-kaiback-precise-erase', 'output_sha256': sha256(OUT / 'kai_back.jpg')}


def main():
    book = FontBook()
    report = {'format': 'rework-chrome-v111', 'files': {}}

    for fname, header in (('save_back.png', 'SAVE'), ('save_back_load.png', 'LOAD')):
        d = render_save_plate(fname, header, book)
        report['files'][fname.replace('.png', '.jpg')] = d
        print(fname, 'done', d['output_sha256'][:12])

    for filename, text in ORNATE.items():
        d = render_ornate_button(SRC / filename.replace('.jpg', '.png'), OUT / filename, text, book)
        report['files'][filename] = d
        print(filename, 'done', d['output_sha256'][:12])

    for filename, text in FUKI_TEXT.items():
        d = render_fuki(SRC / filename.replace('.jpg', '.png'), OUT / filename, text, book)
        report['files'][filename] = d
        print(filename, 'done', d['output_sha256'][:12])

    d = render_kai_back(book)
    report['files']['kai_back.jpg'] = d
    print('kai_back done', d['output_sha256'][:12])

    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('done ->', REPORT)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())