#!/usr/bin/env python3
"""Wave 4: chronicle mode (ch_title.jpg menu backplate, ch_title_btn01-07
state strips, ch_mes01-02 tooltip panels)."""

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
from render_wave1 import OUT, QA, SRC, sha256
from render_wave2 import wrap_to_width
from render_wave3 import cv2_inpaint_both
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
REPORT = ROOT / 'wave4_render_report.json'

WHITE = (255, 255, 255)
BLACK = (0, 0, 0)

# ch_title layout measured on the baked original (cht_left crop evidence).
# franchise blocks: header line(s) then the character/background/misc captions.
CH_BLOCKS = [
    # (header-en, sub-en-or-None, header-center, captions-center-x, captions-ys)
    {
        'header': 'Tsuki wa Higashi ni Hi wa Nishi ni',
        'sub': '~Operation Sanctuary~',
        'erase': (55, 55, 420, 195),
        'hy': 85, 'sy': 115,
        'captions': [('CHARACTERS', 150), ('BACKGROUNDS & MORE', 178)],
        'cx': 100,
    },
    {
        'header': 'Princess Holiday',
        'sub': '~Korogaru Ringotei Sen\'ya Ichiya~',
        'erase': (55, 210, 420, 330),
        'hy': 240, 'sy': 268,
        'captions': [('CHARACTERS', 296), ('BACKGROUNDS & MORE', 322)],
        'cx': 100,
    },
    {
        'header': 'Binary Pot',
        'sub': None,
        'erase': (55, 345, 425, 475),
        'hy': 390, 'sy': None,
        'captions': [('CHARACTERS', 425), ('BACKGROUNDS & MORE', 450)],
        'cx': 100,
    },
]

CH_NOTICE = ('Note: for the characters appearing in the fan box, we did our best '
             'to keep the same voice actors as the main games, but a few have changed '
             'due to illness and other circumstances. Thank you for your understanding.')
CH_NOTICE_ERASE = (55, 485, 425, 595)
CH_NOTICE_CENTER_X = 68

CH_HINT = 'Click the entry you want to view.'
CH_HINT_ERASE = (500, 385, 710, 435)
CH_HINT_CENTER = (600, 410)

CH_RETURN = 'RETURN TO TITLE'
CH_RETURN_ERASE = (495, 460, 710, 505)
CH_RETURN_CENTER = (600, 482)

CH_FOOTER = 'AUGUSTIC CHRONICLE'
CH_FOOTER_ERASE = (30, 545, 560, 600)
CH_FOOTER_CENTER = (230, 573)

CH_BTNS = {
    'ch_title_btn01.jpg': 'CHARACTERS',
    'ch_title_btn02.jpg': 'BG & MORE',
    'ch_title_btn03.jpg': 'CHARACTERS',
    'ch_title_btn04.jpg': 'BG & MORE',
    'ch_title_btn05.jpg': 'CHARACTERS',
    'ch_title_btn06.jpg': 'BG & MORE',
    'ch_title_btn07.jpg': 'RETURN TO TITLE',
}

CH_MES = {
    'ch_mes01.jpg': 'Back to the previous page',
    'ch_mes02.jpg': 'Back to the index',
}


def cyan_glyph_mask(arr):
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    cyan = (b > 130) & (g > 90) & (r < 160) & (b - r > 30)
    white = (r > 195) & (g > 195) & (b > 195)
    return cyan | white


def erase_rect_glyphs(img, rect, detect='cyanwhite'):
    x0, y0, x1, y1 = rect
    arr = np.asarray(img.convert('RGB')).astype(np.int16)
    sub = arr[y0:y1, x0:x1]
    r, g, b = sub[:, :, 0], sub[:, :, 1], sub[:, :, 2]
    cyan = (b > 130) & (g > 90) & (r < 160) & (b - r > 30)
    white = (r > 195) & (g > 195) & (b > 195)
    dark = (r < 120) & (g < 110) & (b < 100)
    glyph = cyan | white | dark
    if not glyph.any():
        return img
    m = dilate_l_mask(Image.fromarray((glyph * 255).astype(np.uint8), 'L'), radius=2)
    full = Image.new('L', img.size, 0)
    full.paste(m, (x0, y0))
    return inpaint_diffusion(img, full, smooth_passes=2)


def render_ch_title(source: Path, output: Path, book: FontBook) -> dict:
    """The chronicle menu plate (opaque bg).  Erases and retypesets every
    Japanese element: franchise headers, captions, notice, hint, return,
    footer logotype."""
    work = Image.open(source).convert('RGB')
    draw_detail = {'blocks': [], 'notice': None, 'hint': None, 'return': None, 'footer': None}

    # erase everything first, then draw on the cleaned plate
    for block in CH_BLOCKS:
        work = erase_rect_glyphs(work, block['erase'])
    work = erase_rect_glyphs(work, CH_NOTICE_ERASE)
    work = erase_rect_glyphs(work, CH_HINT_ERASE)
    work = erase_rect_glyphs(work, CH_RETURN_ERASE)
    work = erase_rect_glyphs(work, CH_FOOTER_ERASE)

    draw = ImageDraw.Draw(work)

    def pop_text(text, cx, cy, max_w, max_h, fill, stroke, start=24, family='rounded_bold', sw=2):
        font, size = fit_font(book, family, text, max_width=max_w, max_height=max_h,
                              start_size=start, min_size=9, stroke_width=sw)
        bbox = draw.textbbox((0, 0), text, font=font, stroke_width=sw)
        tx = int(round(cx - (bbox[0] + bbox[2]) / 2.0))
        ty = int(round(cy - (bbox[1] + bbox[3]) / 2.0))
        draw.text((tx + 1, ty + 2), text, font=font, fill=(70, 60, 80), stroke_width=sw, stroke_fill=(70, 60, 80))
        draw.text((tx, ty), text, font=font, fill=fill, stroke_width=sw, stroke_fill=stroke)
        return {'text': text, 'xy': (tx, ty), 'size': size}

    def left_text(text, x, cy, max_w, max_h, fill, stroke, start=20, family='rounded_bold', sw=1):
        font, size = fit_font(book, family, text, max_width=max_w, max_height=max_h,
                              start_size=start, min_size=9, stroke_width=sw)
        bbox = draw.textbbox((0, 0), text, font=font, stroke_width=sw)
        ty = int(round(cy - (bbox[1] + bbox[3]) / 2.0))
        draw.text((x, ty), text, font=font, fill=fill, stroke_width=sw, stroke_fill=stroke)
        return {'text': text, 'xy': (x, ty), 'size': size}

    blue = (80, 140, 255)
    blue_edge = (230, 240, 255)
    for block in CH_BLOCKS:
        entries = []
        entries.append(pop_text(block['header'], 235, block['hy'], 350, 30, blue, blue_edge, start=25))
        if block['sub']:
            entries.append(pop_text(block['sub'], 235, block['sy'], 330, 24, blue, blue_edge, start=19))
        for caption, cy in block['captions']:
            entries.append(left_text(caption, block['cx'], cy, 300, 22, (90, 150, 240), (235, 240, 255), start=18))
        draw_detail['blocks'].append(entries)

    # notice: small dark text paragraph
    lines = wrap_to_width(book, 'small_regular', 11, CH_NOTICE, 330)
    font = book.font('small_regular', 11)
    y = 500
    positions = []
    for line in lines:
        draw.text((CH_NOTICE_CENTER_X, y), line, font=font, fill=(60, 45, 40))
        positions.append({'text': line, 'y': y})
        y += text_size(font, line, 0)[1] + 3
    draw_detail['notice'] = positions

    draw_detail['hint'] = pop_text(CH_HINT, *CH_HINT_CENTER, 290, 40, (245, 245, 250), (90, 90, 110), start=15)
    draw_detail['return'] = pop_text(CH_RETURN, *CH_RETURN_CENTER, 280, 30, (110, 170, 255), (240, 245, 255), start=22)
    draw_detail['footer'] = pop_text(CH_FOOTER, *CH_FOOTER_CENTER, 380, 40, (255, 255, 255), (60, 90, 160), start=30)

    output.parent.mkdir(parents=True, exist_ok=True)
    work.save(output, format='JPEG', quality=95, subsampling=0, optimize=True)
    draw_detail['recipe'] = 'chronicle-menu-full-retypeset'
    return draw_detail


def render_ch_btn(source: Path, output: Path, text: str, book: FontBook) -> dict:
    """Chronicle button strips: opaque dual-state, same recipe as title strips."""
    from render_wave1 import render_title_strip_inplace
    return render_title_strip_inplace(source, output, text, book)


def render_ch_mes(source: Path, output: Path, text: str, book: FontBook) -> dict:
    """ch_mes tooltip panels: cream rounded strip, dark text — same family
    as sys_alt but alpha-paired single cell with opaque white panel."""
    asset = load_alpha_jpeg(source, cells=1)
    cell = asset.cells[0]
    width, height = cell.size
    arr = np.asarray(cell.color.convert('RGB')).astype(np.int16)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    dark = (r < 140) & (g < 140) & (b < 140)
    if dark.any():
        m = dilate_l_mask(Image.fromarray((dark * 255).astype(np.uint8), 'L'), radius=1)
        fm = np.asarray(m)
        cv2_inpaint_both(cell, fm)
    font, size = fit_font(book, 'small_regular', text, max_width=width - 24,
                          max_height=height - 8, start_size=13, min_size=8, stroke_width=0)
    xy = text_position_for_center(font, text, width / 2, height / 2, 0)
    ImageDraw.Draw(cell.color).text(xy, text, font=font, fill=(40, 40, 48))
    draw_mask_text(cell.alpha, xy, text, font, outer_stroke=0, value=255)
    asset.save(output)
    return {'recipe': 'chronicle-tooltip', 'text': text, 'size': size}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    QA.mkdir(parents=True, exist_ok=True)
    book = FontBook()
    report = {'format': 'august-fan-box-wave4-render-report-v1', 'files': {}}
    files = report['files']

    def finish(filename, detail, output):
        detail['output_sha256'] = sha256(output)
        detail['output_size'] = output.stat().st_size
        files[filename] = detail

    detail = render_ch_title(SRC / 'ch_title.png', OUT / 'ch_title.jpg', book)
    finish('ch_title.jpg', detail, OUT / 'ch_title.jpg')

    for filename, text in CH_BTNS.items():
        detail = render_ch_btn(SRC / filename.replace('.jpg', '.png'), OUT / filename, text, book)
        finish(filename, detail, OUT / filename)

    for filename, text in CH_MES.items():
        detail = render_ch_mes(SRC / filename.replace('.jpg', '.png'), OUT / filename, text, book)
        finish(filename, detail, OUT / filename)

    report['file_count'] = len(files)
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'rendered {report["file_count"]} wave4 files')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())