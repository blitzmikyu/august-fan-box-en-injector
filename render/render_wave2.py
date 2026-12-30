#!/usr/bin/env python3
"""Wave 2: scenario tiles, hover cards, scenario-menu background, quiz frame.

Fanbox-specific surfaces:
- title_btn231..244 opaque dual-state strips (same recipe as wave-1 title)
- title_mes231..245 opaque hover-description cards (cream panel, dark text)
- title_02.jpg scenario menu background: section headers + baked tile titles
  + return caption typeset in English (the locked-tile representation IS the
  baked background text, so it must be English regardless of coverage)
- quiz.jpg/mondai.jpg quiz-mode frame logotypes
"""

from __future__ import annotations

import hashlib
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
from render_wave1 import (
    OUT, QA, SRC,
    TITLE_CYAN_TOP, TITLE_CYAN_BOTTOM, TITLE_MAGENTA_TOP, TITLE_MAGENTA_BOTTOM,
    draw_menu_text, opaque_preview, write_preview_sheet, sha256,
    render_title_strip_inplace,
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
REPORT = ROOT / 'wave2_render_report.json'

WHITE = (255, 255, 255)
BLACK = (0, 0, 0)

SCENARIO_TILES = {
    'title_btn231.jpg': 'A Peaceful, Peaceful Afternoon in the Kingdom',
    'title_btn232.jpg': "Dinner at the Shibugakis'",
    'title_btn233.jpg': 'The Turning Season',
    'title_btn234.jpg': 'When She Changed into the Hakama',
    'title_btn235.jpg': 'Athlete of the Dark',
    'title_btn236.jpg': 'In the Town of a Hundred Dreams',
    'title_btn237.jpg': 'From a Far, Far Distant Land',
    'title_btn238.jpg': 'Big Brother, Dear Brother, Onii-chan',
    'title_btn239.jpg': 'The Black-Eyed Stranger',
    'title_btn240.jpg': 'The Rolling Apple Changes',
    'title_btn241.jpg': 'Love the Absurdity Before Your Eyes',
    'title_btn242.jpg': 'Hasumidai Academy Q&A',
    'title_btn243.jpg': 'Augustic Chronicle',
    'title_btn244.jpg': 'Return to Title',
}

MES_CARDS = {
    'title_mes231.jpg': ('Content featuring Leticia and Shilphy of "Princess Holiday '
        '~Korogaru Ringotei Sen\'ya Ichiya~". It runs a little long, so please take your time and enjoy.'),
    'title_mes232.jpg': ('A story of "Tsuki wa Higashi ni Hi wa Nishi ni ~Operation Sanctuary~" '
        'after Mikoto and Naoki become a couple. It runs a little long, so please take your time and enjoy.'),
    'title_mes233.jpg': ('A story completing Honami\'s ending in "Tsuki wa Higashi ni Hi wa Nishi ni '
        '~Operation Sanctuary~". It also contains some spoilers - players who haven\'t finished the main game, be warned.'),
    'title_mes234.jpg': ('A story featuring Fumio Akiyama, a supporting character of "Tsuki wa Higashi '
        'ni Hi wa Nishi ni ~Operation Sanctuary~". It runs a little long, so please take your time and enjoy.'),
    'title_mes235.jpg': ('A slapstick scenario with the full heroine cast of "Tsuki wa Higashi ni Hi wa '
        'Nishi ni ~Operation Sanctuary~". It runs a little long, so please take your time and enjoy.'),
    'title_mes236.jpg': ('An afterstory of "Binary Pot". Months after the World\'s collapse, a chance for the '
        'old faces to gather once more. Contains slight spoilers - players who haven\'t finished the main game, be warned.'),
    'title_mes237.jpg': ('The teacher duo Yui & Kyouko of "Tsuki wa Higashi ni Hi wa Nishi ni ~Operation Sanctuary~" '
        'mishandle the spacetime transfer device and end up in the Kingdom of Symphonia, the setting of '
        '"Princess Holiday ~Korogaru Ringotei Sen\'ya Ichiya~"...'),
    'title_mes238.jpg': ('A bonus scenario starring Matsuri of "Tsuki wa Higashi ni Hi wa Nishi ni ~Operation Sanctuary~".'),
    'title_mes239.jpg': ('A bonus scenario of "Tsuki wa Higashi ni Hi wa Nishi ni ~Operation Sanctuary~". '
        'A strange report of a suspicious man appearing at the Renge Dormitory...?'),
    'title_mes240.jpg': ('A bonus scenario starring Rachel of "Princess Holiday ~Korogaru Ringotei Sen\'ya Ichiya~". '
        'Fed up with Lettie getting all the attention, she takes action.'),
    'title_mes241.jpg': ('The heroines Matsuri & Chihiro of "Tsuki wa Higashi ni Hi wa Nishi ni ~Operation Sanctuary~" '
        'answer letters from readers in this corner.'),
    'title_mes242.jpg': 'A quiz battle with the heroines of all three games in the mix.',
    'title_mes243.jpg': ('August\'s past game contents, compiled in catalog form. '
        'Even if there are games you haven\'t played, this has you covered!?'),
    'title_mes244.jpg': 'Returns to the title screen.',
    'title_mes245.jpg': 'This scenario is locked until you clear the other scenarios.',
}

# title_02 scenario menu background layout. Positions measured from the baked
# original: section headers and tile captions use a green outlined pop font,
# tile captions white with gray outline in two columns.
HEADERS = [
    # (text, center-x, center-y, size-hint)
    ('SCENARIO CONTENTS', 172, 61),
    ('AUGUST QUIZ BATTLE', 210, 330),
    ('AUGUST WORKS SHOWCASE', 195, 452),
]

# baked tile captions: (english, x-left, y-center, column) — positions match
# the script's button layout: left column x=60 rows y=99/127/158/190/219/249,
# right column x=397 rows y=99/127/158/190/219, utility tiles lower.
BAKED_TILES = [
    ('A Peaceful, Peaceful Afternoon in the Kingdom', 60, 99),
    ("Dinner at the Shibugakis'", 60, 127),
    ('The Turning Season', 60, 158),
    ('When She Changed into the Hakama', 60, 190),
    ('Athlete of the Dark', 60, 219),
    ('In the Town of a Hundred Dreams', 60, 249),
    ('From a Far, Far Distant Land', 397, 99),
    ('Big Brother, Dear Brother, Onii-chan', 397, 127),
    ('The Black-Eyed Stranger', 397, 158),
    ('The Rolling Apple Changes', 397, 190),
    ('Love the Absurdity Before Your Eyes', 397, 219),
    ('Hasumidai Academy Q&A', 60, 368),
    ('Augustic Chronicle', 60, 488),
]
BAKED_RETURN = ('RETURN TO TITLE', 550, 539)


def wrap_to_width(book, family, size, text, max_width):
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


def render_mes_card(source: Path, output: Path, text: str, book: FontBook) -> dict:
    """Cream hover card: inpaint the Japanese paragraph, typeset English.

    The cards are opaque (:c) 290x120 panels, cream with dark gray text on
    the left ~200px and chibi art intruding from the right edge.  We inpaint
    only the text area and re-wrap the English into it.
    """
    src = Image.open(source).convert('RGB')
    width, height = src.size
    arr = np.asarray(src).astype(np.int16)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    # dark gray glyph pixels on cream: low brightness.  The chibi artwork
    # intruding from the bottom-right is saturated color, so text pixels are
    # distinguished as dark pixels whose 7x7 neighborhood is cream-dominant.
    # the cream panel is a flat fill with faint noise, so glyph removal is a
    # direct median-cream replacement — no diffusion needed.  glyph pixels are
    # anything notably darker than the cream baseline inside a cream-dominant
    # neighborhood; the chibi is protected because its neighborhoods are
    # color-dominant, not cream-dominant.
    from PIL import ImageFilter
    lum = (r + g + b) / 3.0
    cream = (r > 210) & (g > 205) & (b > 170) & (r - b > 20)
    cream_img = Image.fromarray((cream * 255).astype(np.uint8), 'L')
    cream_blur = cream_img.filter(ImageFilter.BoxBlur(5))
    cream_dominant = np.asarray(cream_blur) > 110
    # generous luminance gate catches glyph cores AND their antialiased halos
    glyph = (lum < 225) & cream_dominant
    mask = dilate_l_mask(Image.fromarray((glyph * 255).astype(np.uint8), 'L'), radius=2)
    mask_arr = np.asarray(mask) > 0
    arr_out = np.asarray(src).copy().astype(np.float32)
    cream_pixels = arr_out[cream]
    med = np.median(cream_pixels.reshape(-1, 3), axis=0) if len(cream_pixels) else np.array([250.0, 248.0, 228.0])
    # per-pixel cream noise preservation: sample a small random jitter so the
    # fill does not look laser-flat against the noisy panel
    noise = np.random.default_rng(7).normal(0, 2.2, arr_out.shape)
    arr_out[mask_arr] = med + noise[mask_arr]
    # feather the fill boundary one pixel for invisible seams
    edge = dilate_l_mask(mask, radius=1)
    edge_arr = (np.asarray(edge) > 0) & ~mask_arr & (lum < 225) & cream_dominant
    arr_out[edge_arr] = arr_out[edge_arr] * 0.4 + (med + noise[edge_arr]) * 0.6
    clean = Image.fromarray(np.clip(arr_out, 0, 255).astype(np.uint8), 'RGB')

    # typeset: dark gray, small regular, left aligned with margin
    draw = ImageDraw.Draw(clean)
    margin_x = 12
    max_w = int(width * 0.78) - margin_x
    chosen = None
    for size in range(13, 7, -1):
        lines = wrap_to_width(book, 'small_regular', size, text, max_w)
        font = book.font('small_regular', size)
        heights = [text_size(font, line, 0)[1] for line in lines]
        total = sum(heights) + 2 * (len(lines) - 1)
        if total <= height - 16:
            chosen = (size, lines, total, heights)
            break
    if chosen is None:
        size = 8
        lines = wrap_to_width(book, 'small_regular', size, text, max_w)
        font = book.font('small_regular', size)
        heights = [text_size(font, line, 0)[1] for line in lines]
        total = sum(heights) + 2 * (len(lines) - 1)
    else:
        size, lines, total, heights = chosen
        font = book.font('small_regular', size)
    y = (height - total) / 2
    positions = []
    for line, lh in zip(lines, heights):
        draw.text((margin_x, int(round(y))), line, font=font, fill=(52, 52, 56))
        positions.append({'text': line, 'y': int(round(y))})
        y += lh + 2
    output.parent.mkdir(parents=True, exist_ok=True)
    clean.save(output, format='JPEG', quality=95, subsampling=0, optimize=True)
    return {'recipe': 'mes-card-inpaint-rewrap', 'font_size': size, 'lines': positions}


def green_header_mask(arr):
    """Detect the green header glyphs on title_02."""
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    return (g > 100) & (g - r > 30) & (g - b > 40)


def white_caption_mask(arr):
    """Detect the white tile captions with gray outlines on title_02."""
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    return (r > 190) & (g > 190) & (b > 190)


# Exact caption band layout measured on the baked original.  The opaque tile
# buttons cover these positions when scenarios are unlocked, and the locked
# tiles (232/233) are typeset inside their alpha variants instead, so the
# background itself only needs the captions ERASED — never retypeset.  This
# avoids all peek-through mismatch between baked and button text widths.
CAPTION_BANDS = [
    # (x0, y0, x1, y1) inclusive-exclusive erase rectangles, aligned to the
    # exact tile-button layout rectangles (script lsp positions + cell sizes)
    # expanded a few pixels so every baked glyph edge is covered.
    # left column
    (50, 95, 395, 130),   # row 1 y99-127
    (50, 124, 395, 161),  # row 2 y127-158
    (50, 155, 395, 193),  # row 3 y158-190
    (50, 186, 395, 222),  # row 4 y190-219
    (50, 215, 395, 252),  # row 5 y219-249
    (50, 245, 395, 283),  # row 6 y249-280
    # right column
    (385, 95, 780, 130),
    (385, 124, 780, 161),
    (385, 155, 780, 193),
    (385, 186, 780, 222),
    (385, 215, 780, 252),
    # quiz tile row y368-399, chronicle row y488-520, return row y539-571
    (50, 363, 500, 404),
    (50, 483, 560, 525),
    (548, 536, 793, 573),
]

HEADER_BANDS = [
    # (text, erase-rect, center-x, center-y)
    ('SCENARIO CONTENTS', (30, 38, 420, 72), 172, 55),
    ('AUGUST QUIZ BATTLE', (30, 308, 440, 344), 210, 326),
    ('AUGUST WORKS SHOWCASE', (30, 428, 460, 464), 195, 446),
]


def erase_rect_cv2(work: Image.Image, rect) -> Image.Image:
    """Erase a caption band with per-column vertical edge interpolation.

    The bands sit under opaque tile buttons in gameplay, so the requirement
    is a clean ghost-free fill that blends with the washed pastel art — not
    invisible restoration.  Each column is filled by linearly interpolating
    between the rows just above and below the band, then lightly blurred
    horizontally to hide banding.  OpenCV inpainting and naive diffusion
    both fail here: the rectangles are far wider than they are tall, so
    boundary propagation streaks.
    """
    x0, y0, x1, y1 = rect
    arr = np.asarray(work.convert('RGB')).astype(np.float32)
    height, width = arr.shape[:2]
    pad = 3
    top_rows = arr[max(0, y0 - pad):y0, x0:x1]
    bot_rows = arr[y1:min(height, y1 + pad), x0:x1]
    top_col = top_rows.mean(axis=0) if len(top_rows) else np.full((x1 - x0, 3), 255.0)
    bot_col = bot_rows.mean(axis=0) if len(bot_rows) else top_col
    band_h = y1 - y0
    for i in range(band_h):
        t = (i + 1) / (band_h + 1)
        arr[y0 + i, x0:x1] = top_col * (1 - t) + bot_col * t
    out = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), 'RGB')
    # gentle horizontal blur only inside the band to knit the columns together
    band = out.crop((x0, y0, x1, y1)).filter(__import__('PIL.ImageFilter', fromlist=['GaussianBlur']).GaussianBlur(3))
    out.paste(band, (x0, y0))
    return out


def render_title02(source: Path, output: Path, book: FontBook) -> dict:
    """Scenario menu background: erase baked captions, typeset section headers.

    Caption bands are erased by diffusion only; the interactive tile buttons
    carry the visible English captions, and the locked-state tiles 232/233
    carry dimmed English inside their own alpha variants.
    """
    src = Image.open(source).convert('RGB')
    width, height = src.size

    work = src.copy()
    detail = {'headers': [], 'erased_bands': len(CAPTION_BANDS)}

    # erase baked captions glyph-by-glyph: within each band, detect the gray
    # outline pixels (low saturation, mid brightness — the washed art behind
    # is bright, not mid-gray), dilate to swallow the enclosed white fill and
    # antialiasing, then Telea-inpaint the thin glyph shapes.  Rectangular
    # erasure was rejected: it streaks hair/art detail across wide bands.
    try:
        import cv2
        have_cv2 = True
    except ImportError:
        have_cv2 = False
    arr_work = np.asarray(work.convert('RGB')).astype(np.int16)
    full_mask = np.zeros(arr_work.shape[:2], dtype=np.uint8)
    for rect in CAPTION_BANDS:
        x0, y0, x1, y1 = rect
        sub = arr_work[y0:y1, x0:x1]
        r, g, b = sub[:, :, 0], sub[:, :, 1], sub[:, :, 2]
        # gray outline: channels close together, mid brightness (80..200)
        span = np.maximum(np.maximum(r, g), b) - np.minimum(np.minimum(r, g), b)
        mid = (r + g + b) / 3.0
        gray = (span < 30) & (mid > 70) & (mid < 200)
        if not gray.any():
            continue
        gimg = dilate_l_mask(Image.fromarray((gray * 255).astype(np.uint8), 'L'), radius=2)
        # white fill pixels adjacent to the outline
        white = (r > 190) & (g > 190) & (b > 190) & (span < 45)
        near = dilate_l_mask(gimg, radius=3)
        combined = (np.asarray(gimg) > 0) | ((white) & (np.asarray(near) > 0))
        combined_img = dilate_l_mask(Image.fromarray((combined * 255).astype(np.uint8), 'L'), radius=1)
        full_mask[y0:y1, x0:x1] = np.asarray(combined_img)
    if have_cv2 and full_mask.any():
        rgb = np.asarray(work.convert('RGB'))
        inpainted = cv2.inpaint(rgb[:, :, ::-1].copy(), full_mask, 4, cv2.INPAINT_TELEA)
        work = Image.fromarray(inpainted[:, :, ::-1])
    elif full_mask.any():
        work = inpaint_diffusion(work, Image.fromarray(full_mask, 'L'), smooth_passes=2)

    # headers: erase band then draw green pop text
    for text, rect, cx, cy in HEADER_BANDS:
        work = erase_rect_cv2(work, rect)
        font, size = fit_font(book, 'rounded_bold', text, max_width=rect[2] - rect[0] - 30,
                              max_height=30, start_size=28, min_size=12, stroke_width=2)
        xy = text_position_for_center(font, text, cx, cy, 2)
        d = ImageDraw.Draw(work)
        d.text((xy[0] + 1, xy[1] + 2), text, font=font, fill=(60, 80, 60), stroke_width=2, stroke_fill=(60, 80, 60))
        d.text(xy, text, font=font, fill=(40, 170, 70), stroke_width=2, stroke_fill=WHITE)
        detail['headers'].append({'text': text, 'xy': xy, 'size': size})

    output.parent.mkdir(parents=True, exist_ok=True)
    work.save(output, format='JPEG', quality=95, subsampling=0, optimize=True)
    detail['recipe'] = 'scenario-menu-background-erase-captions-typeset-headers'
    return detail


def render_title01(source: Path, output: Path, book: FontBook) -> dict:
    """Main title screen: erase the baked Japanese menu captions.

    The opaque menu buttons carry the English captions, but they are far
    narrower than the baked originals — untypeset, Japanese would peek
    around every button on the most-viewed screen in the game.  The caption
    glyphs are erased with cv2 inpainting over white+gray detection in the
    measured menu zone; nothing is typeset in their place.
    """
    import cv2
    src = Image.open(source).convert('RGB')
    arr = np.asarray(src).astype(np.int16)
    zone = np.zeros(arr.shape[:2], dtype=bool)
    # measured menu strip: rows y90-275, x605-798 (the buttons start x610/640)
    zone[85:280, 605:799] = True
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    # caption fill is neutral VERY bright white (240+); the plaid/menu art
    # tops out lower and is blue-tinted, so a strict neutral+bright gate hits
    # only glyph cores.  the outline shadow follows within a small dilation.
    neutral = (np.abs(r - g) < 16) & (np.abs(g - b) < 16) & (np.abs(r - b) < 16)
    whiteish = neutral & (r > 232) & (g > 232) & (b > 232)
    grayish = neutral & (r > 95) & (r < 195)
    zone_mask_white = whiteish & zone
    wc = dilate_l_mask(Image.fromarray((zone_mask_white * 255).astype(np.uint8), 'L'), radius=2)
    glyph = zone_mask_white | (grayish & zone & (np.asarray(wc) > 0))
    m = dilate_l_mask(Image.fromarray((glyph * 255).astype(np.uint8), 'L'), radius=2)
    fm = np.asarray(m)
    # fill with the dominant light plaid tone + mild noise rather than
    # diffusion inpainting: the caption zone is mostly uniform pale plaid,
    # and boundary-diffusion smears the strong hair/ribbon edge colors into
    # visible blobs.  pixels bordering high-contrast art keep a soft blend.
    arrf = np.asarray(src.convert('RGB')).astype(np.float32)
    sel = fm > 0
    # the caption zone is dominated by pale blue-white plaid; diffusion
    # inpainting smears the strong hair/ribbon/logo edge colors into blobs,
    # so the fill is the measured plaid tone with fine noise.  the opaque
    # menu buttons cover the zone center in gameplay; only soft bright
    # slivers remain at the edges, matching the surround.
    zarr = arrf[85:280, 605:799].reshape(-1, 3)
    bright = zarr[(zarr.mean(axis=1) > 195) & ((zarr[:, 2] - zarr[:, 0]) > 4)]
    med = np.median(bright if len(bright) else zarr, axis=0)
    rng = np.random.default_rng(5)
    noise = rng.normal(0, 4.5, arrf.shape)
    arrf[sel] = med + noise[sel]
    rim = (np.asarray(dilate_l_mask(Image.fromarray(fm, 'L'), radius=1)) > 0) & ~sel
    arrf[rim] = arrf[rim] * 0.55 + (med + noise[rim]) * 0.45
    work = Image.fromarray(np.clip(arrf, 0, 255).astype(np.uint8), 'RGB')
    output.parent.mkdir(parents=True, exist_ok=True)
    work.save(output, format='JPEG', quality=95, subsampling=0, optimize=True)
    return {'recipe': 'title01-caption-erase', 'inpainted_pixels': int((fm > 0).sum())}


def render_locked_tile(source: Path, output: Path, text: str, book: FontBook) -> dict:
    """Dimmed locked-state caption inside the transparent alpha variant.

    The source variants are fully transparent blanks: the original design
    relied on the baked background text for the locked visual.  With the
    background captions erased, the dimmed English caption lives here — the
    architecturally correct owner — in the same white-with-gray-outline look
    as the original baked captions, at reduced contrast.
    """
    asset = load_alpha_jpeg(source, cells=2)
    for index, cell in enumerate(asset.cells):
        width, height = cell.size
        cell.color = Image.new('RGB', (width, height), BLACK)
        cell.alpha = Image.new('L', (width, height), 0)
        font, size = fit_font(book, 'rounded_bold', text, max_width=width - 12,
                              max_height=height - 6, start_size=22, min_size=9, stroke_width=1)
        xy = text_position_for_center(font, text, width / 2, height / 2 + 0.5, 1)
        dim_white = (185, 185, 192)
        ImageDraw.Draw(cell.color).text(xy, text, font=font, fill=dim_white, stroke_width=1, stroke_fill=(90, 90, 100))
        # partial alpha for the dimmed look
        draw_mask_text(cell.alpha, xy, text, font, outer_stroke=1, value=170)
    asset.save(output)
    return {'recipe': 'locked-tile-dimmed-caption', 'text': text}


def pink_logo_mask(color: Image.Image) -> Image.Image:
    arr = np.asarray(color.convert('RGB')).astype(np.int16)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    pink = (r > 180) & (g < 110) & (b > 100) & (r - g > 90)
    white = (r > 200) & (g > 200) & (b > 200)
    mask = Image.fromarray(((pink | white) * 255).astype(np.uint8), 'L')
    return dilate_l_mask(mask, radius=2)


def render_quiz_logo(source: Path, output: Path, book: FontBook) -> dict:
    """The quiz logotype, restyled in English in the same pink pop-art look.

    Creative decision: the quiz mode logotype (a Shikoku 88-temple-pilgrimage
    parody) renders as THE 88-QUESTION QUIZ TRIAL — walkthrough canon calls
    the mode "the battle of eighty-eight questions".
    """
    asset = load_alpha_jpeg(source, cells=1)
    cell = asset.cells[0]
    width, height = cell.size
    # the frame carries nothing but the logotype, so the original is cleared
    # wholesale rather than color-detected: no antialiased ghost can survive.
    cell.color = Image.new('RGB', (width, height), BLACK)
    cell.alpha = Image.new('L', (width, height), 0)

    # the original is one wide line of thick pink pop capitals with a white
    # outline, spanning nearly the full frame width.  the english rendering
    # keeps that proportion: as large as the width allows.
    text = 'THE 88-QUESTION QUIZ TRIAL'
    band_cy = 128
    font, size = fit_font(book, 'rounded_bold', text, max_width=width - 40,
                          max_height=64, start_size=76, min_size=16, stroke_width=3)
    xy = text_position_for_center(font, text, width / 2, band_cy, 3)
    draw = ImageDraw.Draw(cell.color)
    pink = (255, 42, 122)
    draw.text(xy, text, font=font, fill=pink, stroke_width=3, stroke_fill=WHITE)
    draw_mask_text(cell.alpha, xy, text, font, outer_stroke=3, value=255)
    asset.save(output)
    return {'recipe': 'quiz-logotype-redesign', 'text': text, 'font_size': size, 'xy': xy,
            'note': 'creative rendering of the 88-place quiz logotype; see report'}


def cyan_star_mask(color: Image.Image) -> Image.Image:
    arr = np.asarray(color.convert('RGB')).astype(np.int16)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    cyan = (b > 140) & (g > 100) & (r < 130) & (b - r > 60)
    white = (r > 200) & (g > 200) & (b > 200)
    mask = Image.fromarray(((cyan | white) * 255).astype(np.uint8), 'L')
    return dilate_l_mask(mask, radius=2)


def render_mondai(source: Path, output: Path, book: FontBook) -> dict:
    """The star-bracketed question banner, restyled as star-QUESTION-star."""
    asset = load_alpha_jpeg(source, cells=1)
    cell = asset.cells[0]
    width, height = cell.size
    mask = cyan_star_mask(cell.color)
    black = Image.new('RGB', cell.color.size, BLACK)
    zero = Image.new('L', cell.alpha.size, 0)
    cell.color.paste(black, (0, 0), mask)
    cell.alpha.paste(zero, (0, 0), mask)

    # locate original band: alpha rows around y=300 (center of 600) — measure from original alpha before erase
    text = '★ QUESTION ★'
    font, size = fit_font(book, 'rounded_bold', text, max_width=340, max_height=44,
                          start_size=48, min_size=18, stroke_width=2)
    band_cy = height // 2
    xy = text_position_for_center(font, text, width / 2, band_cy, 2)
    draw = ImageDraw.Draw(cell.color)
    cyan_fill = (0, 190, 255)
    draw.text(xy, text, font=font, fill=cyan_fill, stroke_width=2, stroke_fill=WHITE)
    draw_mask_text(cell.alpha, xy, text, font, outer_stroke=2, value=255)
    asset.save(output)
    return {'recipe': 'question-banner-restyle', 'text': text, 'font_size': size, 'xy': xy}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    QA.mkdir(parents=True, exist_ok=True)
    book = FontBook()
    report = {'format': 'august-fan-box-wave2-render-report-v1', 'files': {}}
    files = report['files']

    def finish(filename, detail, output):
        detail['output_sha256'] = sha256(output)
        detail['output_size'] = output.stat().st_size
        files[filename] = detail

    for filename, text in SCENARIO_TILES.items():
        source = SRC / filename.replace('.jpg', '.png')
        output = OUT / filename
        detail = render_title_strip_inplace(source, output, text, book)
        finish(filename, detail, output)

    for filename, text in MES_CARDS.items():
        source = SRC / filename.replace('.jpg', '.png')
        output = OUT / filename
        detail = render_mes_card(source, output, text, book)
        finish(filename, detail, output)

    detail = render_title02(SRC / 'title_02.png', OUT / 'title_02.jpg', book)
    finish('title_02.jpg', detail, OUT / 'title_02.jpg')

    for filename, text in (('title_btn232b.jpg', SCENARIO_TILES['title_btn232.jpg']),
                           ('title_btn233b.jpg', SCENARIO_TILES['title_btn233.jpg'])):
        detail = render_locked_tile(SRC / filename.replace('.jpg', '.png'), OUT / filename, text, book)
        finish(filename, detail, OUT / filename)

    detail = render_title01(SRC / 'title_01.png', OUT / 'title_01.jpg', book)
    finish('title_01.jpg', detail, OUT / 'title_01.jpg')

    detail = render_quiz_logo(SRC / 'quiz.png', OUT / 'quiz.jpg', book)
    finish('quiz.jpg', detail, OUT / 'quiz.jpg')

    detail = render_mondai(SRC / 'mondai.png', OUT / 'mondai.jpg', book)
    finish('mondai.jpg', detail, OUT / 'mondai.jpg')

    report['file_count'] = len(files)
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    # previews
    entries = []
    for filename in sorted(SCENARIO_TILES):
        entries.append((filename, opaque_preview(OUT / filename)))
    write_preview_sheet(entries, QA / 'wave2_tiles.png')

    mes_entries = []
    for filename in sorted(MES_CARDS):
        im = Image.open(OUT / filename).convert('RGB')
        mes_entries.append((filename, im))
    write_preview_sheet(mes_entries, QA / 'wave2_mes.png')

    print(f'rendered {report["file_count"]} wave2 files')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())