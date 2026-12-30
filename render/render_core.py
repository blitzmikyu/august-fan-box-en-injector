#!/usr/bin/env python3
"""Render the August Fan Box baked-image replacement set.

Wave structure mirrors the Operation Sanctuary pipeline: title strips, flat
config buttons, dialogs, sys_alt help panels, then fanbox-specific surfaces
(scenario tiles + hover cards, scenario-menu background, config backplate,
quiz frame, save/memories/replay chrome, chronicle mode).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from toolkit.editops import dilate_l_mask, fill_alpha_rect, fill_rect, inpaint_diffusion
from toolkit.nsalpha import AlphaJpeg, checker_background, load_alpha_jpeg
from toolkit.textrender import (
    FontBook,
    draw_mask_text,
    fit_font,
    text_position_for_center,
    text_size,
)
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
SRC = ROOT / 'src-png'
OUT = ROOT / 'replacements'
QA = ROOT / 'qa'
REPORT = ROOT / 'render_report.json'

CYAN_CORE = (0, 160, 255)
CYAN_EDGE = (120, 203, 255)
TITLE_CYAN_TOP = (76, 214, 255)
TITLE_CYAN_BOTTOM = (0, 143, 230)
TITLE_MAGENTA_TOP = (255, 92, 255)
TITLE_MAGENTA_BOTTOM = (216, 0, 186)
TITLE_WHITE = (255, 255, 255)
TITLE_SHADOW = (75, 75, 88)
HOVER_ORANGE = (255, 159, 0)
BLACK = (0, 0, 0)
WHITE = (255, 255, 255)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def vertical_gradient(size, top, bottom):
    width, height = size
    arr = np.zeros((height, width, 3), dtype=np.uint8)
    denom = max(1, height - 1)
    for y in range(height):
        t = y / denom
        arr[y, :, :] = [round(top[c] * (1 - t) + bottom[c] * t) for c in range(3)]
    return Image.fromarray(arr, 'RGB')


def draw_menu_text(image, text, center, font, stroke, top, bottom):
    """White-outlined gradient menu text with navy drop shadow (Tsuki canon)."""
    x, y = text_position_for_center(font, text, center[0], center[1], stroke)
    draw = ImageDraw.Draw(image)
    shadow_xy = (x + 2, y + 2)
    draw.text(shadow_xy, text, font=font, fill=TITLE_SHADOW, stroke_width=stroke, stroke_fill=TITLE_SHADOW)
    draw.text((x, y), text, font=font, fill=top, stroke_width=stroke, stroke_fill=TITLE_WHITE)
    fill_mask = Image.new('L', image.size, 0)
    ImageDraw.Draw(fill_mask).text((x, y), text, font=font, fill=255)
    image.paste(vertical_gradient(image.size, top, bottom), (0, 0), fill_mask)
    return x, y


def render_title_strip(source: Path, output: Path, background: Image.Image,
                       position, text: str, book: FontBook) -> dict:
    """Opaque dual-state menu strip, background donated from the title bg.

    Same recipe as the Tsuki main menu buttons: crop the background art from
    under the original strip position so the button blends seamlessly.
    """
    src = Image.open(source).convert('RGB')
    if src.width % 2:
        raise ValueError(f'{source.name}: odd dual-state width {src.width}')
    cell_width = src.width // 2
    height = src.height
    x, y = position
    clean = background.crop((x, y, x + cell_width, y + height)).convert('RGB')
    if clean.size != (cell_width, height):
        raise ValueError(f'{source.name}: background crop {clean.size} != {(cell_width, height)}')

    max_size = max(14, height - 6)
    font, size = fit_font(
        book, 'rounded_bold', text,
        max_width=max(1, cell_width - 14),
        max_height=max(1, height - 8),
        start_size=max_size, min_size=9, stroke_width=3,
    )
    out = Image.new('RGB', src.size)
    positions = []
    for cell, (top, bottom) in enumerate(((TITLE_CYAN_TOP, TITLE_CYAN_BOTTOM),
                                          (TITLE_MAGENTA_TOP, TITLE_MAGENTA_BOTTOM))):
        tile = clean.copy()
        xy = draw_menu_text(tile, text, (cell_width / 2, height / 2 + 0.5), font, 3, top, bottom)
        out.paste(tile, (cell * cell_width, 0))
        positions.append({'cell': cell, 'xy': xy})
    output.parent.mkdir(parents=True, exist_ok=True)
    out.save(output, format='JPEG', quality=95, subsampling=0, optimize=True)
    return {
        'recipe': 'opaque-dual-state-title-strip',
        'text': text, 'font_size': size, 'positions': positions,
        'background_crop': [x, y, x + cell_width, y + height],
    }


def main():
    book = FontBook()
    print(book.describe())

if __name__ == '__main__':
    main()