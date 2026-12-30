#!/usr/bin/env python3
"""Wave 1: title menu strips, flat config buttons, dialogs, sys_alt panels.

Mirrors the Operation Sanctuary wave-1 recipes with fanbox specifics:
title strips inpaint their own baked caption (the strips carry self-contained
background art), flat buttons regenerate the alpha mask only, dialogs and
help panels use the established cyan-on-black / dark-on-cream recipes.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from toolkit.editops import dilate_l_mask, fill_alpha_rect, fill_rect, inpaint_diffusion
from toolkit.nsalpha import checker_background, load_alpha_jpeg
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
REPORT = ROOT / 'wave1_render_report.json'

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

# ---------------------------------------------------------------- canon text

TITLE_MAIN = {
    'title_btn011.jpg': 'START',
    'title_btn012.jpg': 'CONTINUE',
    'title_btn013.jpg': 'CG MODE',
    'title_btn014.jpg': 'MEMORIES',
    'title_btn015.jpg': 'SETTINGS',
    'title_btn016.jpg': 'QUIT GAME',
}

FLAT_BUTTON_TEXT = {
    'sys_btn_all': 'All',
    'sys_btn_ari': 'On',
    'sys_btn_full': 'Fullscreen',
    'sys_btn_hnomi': 'H scenes only',
    'sys_btn_kaizyo': 'Stop',
    'sys_btn_kd': 'Read only',
    'sys_btn_keizoku': 'Keep',
    'sys_btn_l_click': 'Left click',
    'sys_btn_nasi': 'Off',
    'sys_btn_off': 'OFF',
    'sys_btn_on': 'ON',
    'sys_btn_r_click': 'Right click',
    'sys_btn_saisyo': 'Minimize',
    'sys_btn_sinai': 'Keep',
    'sys_btn_suru': 'Cut',
    'sys_btn_window': 'Window',
}

CONFIRM_DIALOGS = {
    'diag_game.jpg': ('Quit the game?', 'Are you sure?'),
    'diag_load.jpg': ('Load this save?', 'Are you sure?'),
    'diag_overwrite.jpg': ('Overwrite this save?', 'Are you sure?'),
    'diag_selectback.jpg': ('Return to the previous choice?', 'Are you sure?'),
    'diag_title.jpg': ('Return to the title screen?', 'Are you sure?'),
}

NOTICE_DIALOGS = {
    'diag_quick.jpg': ('Quick save', 'complete.', ''),
    'diag_honpen.jpg': ('This feature is', 'only available', 'in the main story.'),
    'diag_kaisou.jpg': ('This feature is', 'unavailable in', 'Memories/Extras.'),
    'diag_taiken.jpg': ('This feature is', 'unavailable in', 'the trial version.'),
    'diag_fng.jpg': ('Function-key', 'shortcuts disabled.', ''),
    'diag_fok.jpg': ('Function-key', 'shortcuts enabled.', ''),
}

SYS_ALT_TEXT = {
    'sys_alt_00.jpg': 'Press F12 or Insert to view the shortcut list.',
    'sys_alt_01.jpg': 'Switch between fullscreen and windowed mode.',
    'sys_alt_02.jpg': 'Auto mode advances text without clicking.',
    'sys_alt_03.jpg': 'Fastest speed: no wait.',
    'sys_alt_04.jpg': 'Text cannot advance while voice is playing, regardless of speed.',
    'sys_alt_05.jpg': '"Read only" stops skipping when unread text appears.',
    'sys_alt_06.jpg': '"Keep" keeps voice playing when text advances.',
    'sys_alt_07.jpg': 'If transitions feel slow, select "Off".',
    'sys_alt_08.jpg': 'Set this to your preference.',
    'sys_alt_09.jpg': 'Unless "Off" is selected, BGM volume decreases while voice plays.',
    'sys_alt_10.jpg': 'Set this to your preference.',
    'sys_alt_11.jpg': 'To use ESC as cancel, choose "Right-click".',
    'sys_alt_12.jpg': 'Voices are an important part of the presentation. We recommend turning all voices on.',
}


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
    x, y = text_position_for_center(font, text, center[0], center[1], stroke)
    draw = ImageDraw.Draw(image)
    shadow_xy = (x + 2, y + 2)
    draw.text(shadow_xy, text, font=font, fill=TITLE_SHADOW, stroke_width=stroke, stroke_fill=TITLE_SHADOW)
    draw.text((x, y), text, font=font, fill=top, stroke_width=stroke, stroke_fill=TITLE_WHITE)
    fill_mask = Image.new('L', image.size, 0)
    ImageDraw.Draw(fill_mask).text((x, y), text, font=font, fill=255)
    image.paste(vertical_gradient(image.size, top, bottom), (0, 0), fill_mask)
    return x, y


def fill_holes_bool(mask: np.ndarray) -> np.ndarray:
    """Fill background enclaves inside a binary contour mask."""
    inv = ~mask
    h, w = mask.shape
    reachable = np.zeros_like(mask)
    from collections import deque
    q = deque()
    for x in range(w):
        for y in (0, h - 1):
            if inv[y, x] and not reachable[y, x]:
                reachable[y, x] = True
                q.append((y, x))
    for y in range(h):
        for x in (0, w - 1):
            if inv[y, x] and not reachable[y, x]:
                reachable[y, x] = True
                q.append((y, x))
    while q:
        y, x = q.popleft()
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            ny, nx = y + dy, x + dx
            if (0 <= ny < h and 0 <= nx < w and inv[ny, nx]
                    and not reachable[ny, nx]):
                reachable[ny, nx] = True
                q.append((ny, nx))
    return mask | (inv & ~reachable)


def glyph_mask(cell: Image.Image, state: int) -> Image.Image:
    """Detect baked caption glyph pixels in a title-strip cell.

    Only the cell's own caption outline color is detected (cyan for the
    normal state, magenta for the hover state) — the two states never share
    colors in the source art, and restricting the hue keeps skin/hair tones
    in the background art out of the mask.  The outline contour is closed,
    dilated, and hole-filled so it also covers the white interior fill; a
    shifted copy covers the offset navy drop shadow.
    """
    arr = np.asarray(cell.convert('RGB')).astype(np.int16)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    if state == 0:
        outline = (b > 150) & (g > 120) & (r < 130) & (b - r > 60)
    else:
        outline = (r > 200) & (b > 130) & (g < 110) & (r - g > 110)
    if not outline.any():
        return Image.new('L', cell.size, 0)
    base = dilate_l_mask(Image.fromarray((outline * 255).astype(np.uint8), 'L'), radius=1)
    filled = fill_holes_bool(np.asarray(base) > 0)
    mask = dilate_l_mask(Image.fromarray((filled * 255).astype(np.uint8), 'L'), radius=3)
    # cover the down-right drop shadow with a shifted copy of the glyph shape
    shifted = np.zeros_like(np.asarray(mask) > 0)
    src = np.asarray(mask) > 0
    shifted[4:, 4:] = src[:-4, :-4]
    merged = (np.asarray(mask) > 0) | shifted
    return Image.fromarray((merged * 255).astype(np.uint8), 'L')


def caption_diff_mask(cell0: Image.Image, cell1: Image.Image) -> Image.Image:
    """Mask pixels that differ between the two state cells.

    The normal/hover cells share identical background art; only the caption
    fill/outline hue differs.  Wherever the cells differ is therefore
    caption-related regardless of how antialiased the outline is.  The mask
    is dilated and hole-filled to cover enclosed interiors, then a shifted
    copy covers the identical-in-both-cells drop shadow beneath the glyphs.
    """
    a = np.asarray(cell0.convert('RGB')).astype(np.int16)
    b = np.asarray(cell1.convert('RGB')).astype(np.int16)
    diff = (np.abs(a - b).sum(axis=2) > 24)
    if not diff.any():
        return Image.new('L', cell0.size, 0)
    mask = dilate_l_mask(Image.fromarray((diff * 255).astype(np.uint8), 'L'), radius=1)
    filled = fill_holes_bool(np.asarray(mask) > 0)
    mask = dilate_l_mask(Image.fromarray((filled * 255).astype(np.uint8), 'L'), radius=3)
    src = np.asarray(mask) > 0
    shifted = np.zeros_like(src)
    shifted[4:, 4:] = src[:-4, :-4]
    merged = src | shifted
    return Image.fromarray((merged * 255).astype(np.uint8), 'L')


def render_title_strip_inplace(source: Path, output: Path, text: str, book: FontBook) -> dict:
    """Inpaint each cell's baked caption and typeset the English replacement.

    Fanbox title strips carry self-contained background art (unlike Tsuki,
    where strips were cropped from the title bg), so the clean plate comes
    from diffusion-inpainting the strip itself.  The inpaint mask comes from
    the cross-cell difference, which captures the caption shape exactly.
    """
    src = Image.open(source).convert('RGB')
    if src.width % 2:
        raise ValueError(f'{source.name}: odd dual-state width {src.width}')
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
    mask = caption_diff_mask(cell0, cell1)
    out = Image.new('RGB', src.size)
    positions = []
    for cell, (top, bottom) in enumerate(((TITLE_CYAN_TOP, TITLE_CYAN_BOTTOM),
                                          (TITLE_MAGENTA_TOP, TITLE_MAGENTA_BOTTOM))):
        tile = cell0.copy() if cell == 0 else cell1.copy()
        tile = inpaint_diffusion(tile, mask, smooth_passes=2)
        xy = draw_menu_text(tile, text, (cell_width / 2, height / 2 + 0.5), font, 3, top, bottom)
        out.paste(tile, (cell * cell_width, 0))
        positions.append({'cell': cell, 'xy': xy, 'inpainted_pixels': int((np.asarray(mask) > 0).sum())})
    output.parent.mkdir(parents=True, exist_ok=True)
    out.save(output, format='JPEG', quality=95, subsampling=0, optimize=True)
    return {
        'recipe': 'opaque-dual-state-inplace-inpaint',
        'text': text, 'font_size': size, 'positions': positions,
    }


def render_flat_button(source: Path, output: Path, text: str, book: FontBook) -> dict:
    asset = load_alpha_jpeg(source, cells=2)
    cell_reports = []
    for index, cell in enumerate(asset.cells):
        width, height = cell.size
        cell.alpha = Image.new('L', (width, height), 0)
        font, size = fit_font(
            book, 'small_bold', text,
            max_width=max(1, width - 2),
            max_height=max(1, height - 3),
            start_size=max(8, height - 4), min_size=5, stroke_width=0,
        )
        xy = text_position_for_center(font, text, width / 2, height / 2 + 0.5, 0)
        draw_mask_text(cell.alpha, xy, text, font, outer_stroke=0, value=255)
        cell_reports.append({'cell': index, 'font_size': size, 'xy': xy})
    asset.save(output)
    return {'recipe': 'flat-config-button-mask-only', 'text': text, 'cells': cell_reports}


def render_yes_no(source: Path, output: Path, text: str, book: FontBook) -> dict:
    asset = load_alpha_jpeg(source, cells=2)
    cell_reports = []
    for index, cell in enumerate(asset.cells):
        width, height = cell.size
        cell.color = Image.new('RGB', (width, height), BLACK)
        cell.alpha = Image.new('L', (width, height), 0)
        font, size = fit_font(
            book, 'rounded_bold', text,
            max_width=width - 6, max_height=height - 5,
            start_size=30, min_size=14, stroke_width=0,
        )
        fill = WHITE if index == 0 else HOVER_ORANGE
        xy = text_position_for_center(font, text, width / 2, height / 2 + 1, 0)
        ImageDraw.Draw(cell.color).text(xy, text, font=font, fill=fill)
        draw_mask_text(cell.alpha, xy, text, font, outer_stroke=0, value=255)
        cell_reports.append({'cell': index, 'fill': fill, 'font_size': size, 'xy': xy})
    asset.save(output)
    return {'recipe': 'yes-no-transparent-text', 'text': text, 'cells': cell_reports}


def draw_cyan_line(color, alpha, text, center, font, stroke=1):
    xy = text_position_for_center(font, text, center[0], center[1], stroke)
    ImageDraw.Draw(color).text(xy, text, font=font, fill=CYAN_CORE, stroke_width=stroke, stroke_fill=CYAN_EDGE)
    draw_mask_text(alpha, xy, text, font, outer_stroke=stroke, value=255)
    return xy


def render_confirm_dialog(source: Path, output: Path, lines, book: FontBook) -> dict:
    asset = load_alpha_jpeg(source, cells=1)
    cell = asset.cells[0]
    width, height = cell.size
    cell.color = Image.new('RGB', (width, height), BLACK)
    cell.alpha = Image.new('L', (width, height), 0)
    probe = max(lines, key=len)
    font, size = fit_font(
        book, 'rounded_bold', probe,
        max_width=width - 44, max_height=26,
        start_size=22, min_size=15, stroke_width=1,
    )
    positions = []
    for line, center_y in zip(lines, (47, 80)):
        xy = draw_cyan_line(cell.color, cell.alpha, line, (width / 2, center_y), font, 1)
        positions.append({'text': line, 'xy': xy})
    slash_font = book.font('rounded_bold', 24)
    draw_cyan_line(cell.color, cell.alpha, '/', (width / 2, 116), slash_font, 1)
    asset.save(output)
    return {'recipe': 'confirmation-dialog-transparent-text', 'font_size': size, 'lines': positions}


def cyan_source_mask(color: Image.Image) -> Image.Image:
    arr = np.asarray(color.convert('RGB'))
    r = arr[:, :, 0].astype(np.int16)
    g = arr[:, :, 1].astype(np.int16)
    b = arr[:, :, 2].astype(np.int16)
    cyan = (b > 130) & (g > 75) & (r < 165) & (b > r + 45) & (g > r + 20)
    mask = Image.fromarray((cyan * 255).astype(np.uint8), 'L')
    return dilate_l_mask(mask, radius=1)


def erase_by_mask(color, alpha, mask) -> None:
    black = Image.new('RGB', color.size, BLACK)
    zero = Image.new('L', alpha.size, 0)
    color.paste(black, (0, 0), mask)
    alpha.paste(zero, (0, 0), mask)


def fit_multiline_font(book, family, lines, max_width, max_height, start_size, min_size, spacing):
    lines = [line for line in lines if line]
    for size in range(start_size, min_size - 1, -1):
        font = book.font(family, size)
        widths = []
        heights = []
        for line in lines:
            w, h = text_size(font, line, 1)
            widths.append(w)
            heights.append(h)
        total_height = sum(heights) + spacing * max(0, len(lines) - 1)
        if widths and max(widths) <= max_width and total_height <= max_height:
            return font, size, total_height
    font = book.font(family, min_size)
    heights = [text_size(font, line, 1)[1] for line in lines]
    return font, min_size, sum(heights) + spacing * max(0, len(lines) - 1)


def render_notice_dialog(source: Path, output: Path, lines, book: FontBook) -> dict:
    asset = load_alpha_jpeg(source, cells=1)
    cell = asset.cells[0]
    width, height = cell.size
    erase = dilate_l_mask(cyan_source_mask(cell.color), radius=1)
    erase_arr = np.asarray(erase) > 0
    erase_arr[:, 280:] = False
    erase_arr[:24, :] = False
    erase = Image.fromarray((erase_arr * 255).astype(np.uint8), 'L')
    erase_pixels = int(erase_arr.sum())
    erase_by_mask(cell.color, cell.alpha, erase)
    active_lines = tuple(line for line in lines if line)
    font, size, total_height = fit_multiline_font(
        book, 'rounded_bold', active_lines,
        max_width=214, max_height=104, start_size=21, min_size=13, spacing=8,
    )
    positions = []
    center_x = 116
    y = (height - total_height) / 2
    for line in active_lines:
        line_height = text_size(font, line, 1)[1]
        xy = draw_cyan_line(cell.color, cell.alpha, line, (center_x, y + line_height / 2), font, 1)
        positions.append({'text': line, 'xy': xy})
        y += line_height + 8
    asset.save(output)
    return {'recipe': 'notice-dialog-preserve-chibi-art', 'font_size': size,
            'lines': positions, 'erased_cyan_pixels': erase_pixels}


def wrap_text(book, family, size, text, max_width):
    font = book.font(family, size)
    words = text.split()
    lines = []
    current = ''
    for word in words:
        candidate = word if not current else current + ' ' + word
        if text_size(font, candidate, 0)[0] <= max_width or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def render_sys_alt(source: Path, output: Path, text: str, book: FontBook) -> dict:
    asset = load_alpha_jpeg(source, cells=1)
    cell = asset.cells[0]
    width, height = cell.size
    inner = (7, 5, width - 7, height - 5)
    fill_rect(cell.color, inner, WHITE)
    fill_alpha_rect(cell.alpha, inner, 204)
    chosen = None
    for size in range(14, 8, -1):
        lines = wrap_text(book, 'small_regular', size, text, width - 24)
        if len(lines) <= 3:
            line_heights = [text_size(book.font('small_regular', size), line, 0)[1] for line in lines]
            total = sum(line_heights) + 2 * max(0, len(lines) - 1)
            if total <= height - 12:
                chosen = (size, lines, total)
                break
    if chosen is None:
        size = 9
        lines = wrap_text(book, 'small_regular', size, text, width - 24)
        total = height - 12
    else:
        size, lines, total = chosen
    font = book.font('small_regular', size)
    y = (height - total) / 2
    draw = ImageDraw.Draw(cell.color)
    positions = []
    for line in lines:
        line_height = text_size(font, line, 0)[1]
        xy = (12, int(round(y)))
        draw.text(xy, line, font=font, fill=(20, 20, 20))
        draw_mask_text(cell.alpha, xy, line, font, outer_stroke=0, value=255)
        positions.append({'text': line, 'xy': xy})
        y += line_height + 2
    asset.save(output)
    return {'recipe': 'system-help-panel', 'font_size': size, 'lines': positions}


def flat_button_names():
    names = []
    for stem in sorted(FLAT_BUTTON_TEXT):
        names.append(stem + '.jpg')
        names.append(stem + '_selected.jpg')
    return names


def alpha_preview(path: Path, cells: int) -> Image.Image:
    asset = load_alpha_jpeg(path, cells=cells)
    width = asset.visible_width
    height = asset.height
    out = Image.new('RGB', (width * cells + 8 * (cells - 1), height))
    for index, cell in enumerate(asset.cells):
        preview = cell.composite(checker_background((width, height), 8))
        out.paste(preview, (index * (width + 8), 0))
    return out


def opaque_preview(path: Path) -> Image.Image:
    im = Image.open(path).convert('RGB')
    cell_width = im.width // 2
    out = Image.new('RGB', (im.width + 8, im.height), (40, 40, 48))
    out.paste(im.crop((0, 0, cell_width, im.height)), (0, 0))
    out.paste(im.crop((cell_width, 0, im.width, im.height)), (cell_width + 8, 0))
    return out


def write_preview_sheet(entries, path: Path) -> None:
    from PIL import ImageFont
    label_font = ImageFont.load_default()
    width = max((im.width for _, im in entries), default=1) + 8
    height = sum(im.height + 22 for _, im in entries) + 8
    sheet = Image.new('RGB', (width, height), (48, 48, 48))
    draw = ImageDraw.Draw(sheet)
    y = 4
    for name, im in entries:
        draw.text((5, y), name, fill=(255, 96, 96), font=label_font)
        y += 16
        sheet.paste(im, (4, y))
        y += im.height + 6
    path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(path)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    QA.mkdir(parents=True, exist_ok=True)
    book = FontBook()
    report = {'format': 'august-fan-box-wave1-render-report-v1', 'fonts': book.describe(), 'files': {}}
    files = report['files']

    def finish(filename, detail, output):
        detail['output_sha256'] = sha256(output)
        detail['output_size'] = output.stat().st_size
        files[filename] = detail

    for filename, text in TITLE_MAIN.items():
        source = SRC / filename.replace('.jpg', '.png')
        output = OUT / filename
        detail = render_title_strip_inplace(source, output, text, book)
        finish(filename, detail, output)

    for filename in flat_button_names():
        stem = filename[:-4]
        base = stem[:-9] if stem.endswith('_selected') else stem
        source = SRC / (stem + '.png')
        if not source.exists():
            continue
        output = OUT / filename
        detail = render_flat_button(source, output, FLAT_BUTTON_TEXT[base], book)
        finish(filename, detail, output)

    for filename, text in {'diag_yes.jpg': 'Yes', 'diag_no.jpg': 'No'}.items():
        source = SRC / filename.replace('.jpg', '.png')
        output = OUT / filename
        detail = render_yes_no(source, output, text, book)
        finish(filename, detail, output)

    for filename, lines in CONFIRM_DIALOGS.items():
        source = SRC / filename.replace('.jpg', '.png')
        output = OUT / filename
        detail = render_confirm_dialog(source, output, lines, book)
        finish(filename, detail, output)

    for filename, lines in NOTICE_DIALOGS.items():
        source = SRC / filename.replace('.jpg', '.png')
        output = OUT / filename
        detail = render_notice_dialog(source, output, lines, book)
        finish(filename, detail, output)

    for filename, text in SYS_ALT_TEXT.items():
        source = SRC / filename.replace('.jpg', '.png')
        output = OUT / filename
        detail = render_sys_alt(source, output, text, book)
        finish(filename, detail, output)

    report['file_count'] = len(files)
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    groups = {'title': [], 'flat': [], 'dialogs': [], 'sys_alt': []}
    for filename in sorted(files):
        path = OUT / filename
        if filename.startswith('title_btn'):
            groups['title'].append((filename, opaque_preview(path)))
        elif filename.startswith('sys_btn'):
            groups['flat'].append((filename, alpha_preview(path, 2)))
        elif filename.startswith('sys_alt'):
            groups['sys_alt'].append((filename, alpha_preview(path, 1)))
        elif filename.startswith(('diag_yes', 'diag_no')):
            groups['dialogs'].append((filename, alpha_preview(path, 2)))
        elif filename.startswith('diag'):
            groups['dialogs'].append((filename, alpha_preview(path, 1)))
    for group, entries in groups.items():
        write_preview_sheet(entries, QA / f'wave1_{group}.png')

    print(f'rendered {report["file_count"]} wave1 files -> {OUT}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())