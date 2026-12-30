#!/usr/bin/env python3
"""v1.1.1 rework: all opaque dual-state strips.

The v1.1.0 lane Telea-inpainted through cross-cell diff masks that flood
~93% of each strip — diffusion clouds were inevitable. The rework inpaints
with Navier-Stokes instead, which diffuses the simple strip gradients into
smooth washes without Telea's hard-edged cloud artifacts, and adds a light
grain so the fill doesn't look laser-flat next to the JPEG-noisy original.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image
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
from toolkit.erasekit import inpaint_rgb
from toolkit.textrender import FontBook, fit_font
from render_wave1 import (
    OUT, SRC, sha256,
    TITLE_CYAN_TOP, TITLE_CYAN_BOTTOM, TITLE_MAGENTA_TOP, TITLE_MAGENTA_BOTTOM,
    draw_menu_text,
)
from render_wave2 import SCENARIO_TILES
from render_wave4 import CH_BTNS

ROOT = Path(__file__).resolve().parent
REPORT = ROOT / 'rework_strips_report.json'

TITLE_MAIN = {
    'title_btn011.jpg': 'START',
    'title_btn012.jpg': 'CONTINUE',
    'title_btn013.jpg': 'CG MODE',
    'title_btn014.jpg': 'MEMORIES',
    'title_btn015.jpg': 'SETTINGS',
    'title_btn016.jpg': 'QUIT GAME',
}


def hue_glyph_mask(cell, state):
    arr = np.asarray(cell.convert('RGB')).astype(np.int16)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    lum = arr.mean(axis=2)
    if state == 0:
        outline = (b > 150) & (g > 120) & (r < 130) & (b - r > 60)
    else:
        outline = (r > 200) & (b > 130) & (g < 110) & (r - g > 110)
    white = (r > 215) & (g > 215) & (b > 215)
    shadow = (lum < 130) & (b >= r) & (r > 40) & (lum > 55)
    seed = outline.copy()
    grown = dilate_l_mask(Image.fromarray((seed * 255).astype(np.uint8), 'L'), radius=2)
    grownm = np.asarray(grown) > 0
    mask = seed | (white & grownm)
    mask = dilate_l_mask(Image.fromarray((mask * 255).astype(np.uint8), 'L'), radius=1)
    mm = np.asarray(mask) > 0
    closed = dilate_l_mask(Image.fromarray((mm * 255).astype(np.uint8), 'L'), radius=1)
    mask2 = np.asarray(closed) > 0
    near = dilate_l_mask(Image.fromarray((mask2 * 255).astype(np.uint8), 'L'), radius=2)
    mask2 |= (shadow & (np.asarray(near) > 0))
    mask2 = np.asarray(dilate_l_mask(Image.fromarray((mask2 * 255).astype(np.uint8), 'L'), radius=1)) > 0
    return mask2


def render_strip(source: Path, output: Path, text: str, book: FontBook) -> dict:
    src = Image.open(source).convert('RGB')
    if src.width % 2:
        raise ValueError(f'{source.name}: odd width')
    cell_width = src.width // 2
    height = src.height
    font, size = fit_font(
        book, 'rounded_bold', text,
        max_width=max(1, cell_width - 14),
        max_height=max(1, height - 8),
        start_size=max(14, height - 6), min_size=9, stroke_width=3,
    )
    cell0 = src.crop((0, 0, cell_width, height)).convert('RGB')
    cell1 = src.crop((cell_width, 0, cell_width * 2, height)).convert('RGB')
    out = Image.new('RGB', src.size)
    rng = np.random.default_rng(17)
    for cell_index, (cell, state, colors) in enumerate([
            (cell0, 0, (TITLE_CYAN_TOP, TITLE_CYAN_BOTTOM)),
            (cell1, 1, (TITLE_MAGENTA_TOP, TITLE_MAGENTA_BOTTOM))]):
        mask = hue_glyph_mask(cell, state)
        tile = inpaint_rgb(cell, mask, radius=2.5, method='ns')
        # light grain inside the inpainted area so the wash is not laser-flat
        arr = np.asarray(tile).astype(np.float32)
        noise = rng.normal(0, 1.8, arr.shape)
        arr[mask] += noise[mask]
        tile = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), 'RGB')
        top, bottom = colors
        xy = draw_menu_text(tile, text, (cell_width / 2, height / 2 + 0.5), font, 3, top, bottom)
        out.paste(tile, (cell_index * cell_width, 0))
    output.parent.mkdir(parents=True, exist_ok=True)
    out.save(output, format='JPEG', quality=95, subsampling=0, optimize=True)
    return {'recipe': 'v111-ns-strip-inpaint', 'text': text, 'font_size': size,
            'output_sha256': sha256(output)}


def main():
    book = FontBook()
    report = {'format': 'rework-strips-v111', 'files': {}}

    all_strips = {}
    all_strips.update(TITLE_MAIN)
    all_strips.update(SCENARIO_TILES)
    all_strips.update(CH_BTNS)

    for filename, text in sorted(all_strips.items()):
        source = SRC / filename.replace('.jpg', '.png')
        if not source.exists():
            print('missing source for', filename)
            continue
        detail = render_strip(source, OUT / filename, text, book)
        report['files'][filename] = detail
    print(f'reworked {len(report["files"])} strips')
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())